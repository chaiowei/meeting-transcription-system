import asyncio
import shutil
import time
import uuid
from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.adapters.stt_groq import GroqSttAdapter
from app.config import GEMINI_API_KEY, GROQ_API_KEY, IS_RENDER, MAX_CHUNK_SECONDS, UPLOAD_DIR
from app.services.audio_preprocess import enhance_audio, split_audio
from app.services.corrections_store import save_correction
from app.services.google_drive_store import upload_audio, upload_transcript
from app.services.llm_correction import LlmCorrectionService
from app.services.meeting_summary import MeetingSummaryService
from app.services.notion_store import create_meeting_archive, finalize_meeting_archive
from app.services.terminology import add_terminology, load_terminology

STT_ENGINE_LABEL = "Groq Whisper large-v3"

app = FastAPI(title="會議轉錄系統 API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

# meeting_id -> {"status": "processing"|"done"|"error", "stage": str, "current": int,
#                "total": int, ...結果欄位 或 "message"(錯誤訊息)}
# 單一使用者的輕量進度追蹤，用行程內記憶體即可，不需要額外的佇列/資料庫。
TRANSCRIBE_JOBS: dict[str, dict] = {}

# 單一步驟逾時保護：ffmpeg/Groq/Gemini若真的卡住(非報錯,是永遠不返回)，
# 沒有這個保護狀態會永遠停在processing、使用者也看不出是卡住還是正常在跑。
# 30分鐘：實測過本機處理2小時14分的真實會議錄音，前處理花了16分鐘(上次同類型
# 檔案只要9.4分鐘，處理時間本身就有變動)，15分鐘門檻太緊會誤殺正常在跑的長檔案。
AUDIO_STEP_TIMEOUT_SECONDS = 1800
API_CALL_TIMEOUT_SECONDS = 300  # 5分鐘，單次Groq轉錄或Gemini校正呼叫（重試邏輯見retry_utils）


async def _run_with_timeout(func, *args, timeout: int, timeout_message: str):
    try:
        return await asyncio.wait_for(asyncio.to_thread(func, *args), timeout=timeout)
    except asyncio.TimeoutError:
        raise TimeoutError(timeout_message) from None


@app.post("/api/transcribe/start")
async def transcribe_start(file: UploadFile = File(...), enhance: bool = Form(True)):
    if not GROQ_API_KEY:
        raise HTTPException(status_code=500, detail="缺少 GROQ_API_KEY，請先在 backend/.env 設定")
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="缺少 GEMINI_API_KEY，請先在 backend/.env 設定")

    meeting_id = f"{int(time.time())}_{uuid.uuid4().hex[:6]}"
    work_dir = UPLOAD_DIR / meeting_id
    work_dir.mkdir(parents=True, exist_ok=True)

    safe_filename = Path(file.filename or "audio").name
    raw_path = work_dir / f"raw_{safe_filename}"
    with open(raw_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    now = time.time()
    TRANSCRIBE_JOBS[meeting_id] = {
        "status": "processing",
        "stage": "已上傳，準備前處理",
        "current": 0,
        "total": 0,
        "started_at": now,
        "stage_started_at": now,
    }
    asyncio.create_task(_run_transcription_job(meeting_id, work_dir, raw_path, safe_filename, enhance))

    return {"meeting_id": meeting_id}


@app.get("/api/transcribe/{meeting_id}/status")
async def transcribe_status(meeting_id: str):
    job = TRANSCRIBE_JOBS.get(meeting_id)
    if not job:
        raise HTTPException(status_code=404, detail="找不到這個轉錄工作")

    result = dict(job)
    if job.get("status") == "processing":
        now = time.time()
        result["elapsed_seconds"] = int(now - job.get("started_at", now))
        result["stage_elapsed_seconds"] = int(now - job.get("stage_started_at", now))
    return result


def _set_stage(job: dict, stage: str, **extra):
    job.update(stage=stage, stage_started_at=time.time(), **extra)


async def _run_transcription_job(meeting_id: str, work_dir: Path, raw_path: Path, safe_filename: str, enhance: bool):
    job = TRANSCRIBE_JOBS[meeting_id]
    try:
        timeout_hint = "（Render免費方案CPU很弱，長檔案建議改用本機伺服器處理）" if IS_RENDER else "（可能是檔案太長或本機資源不足，可考慮重跑一次）"

        _set_stage(job, "語音強化中(降噪)" if enhance else "音量正規化中")
        enhanced_path = work_dir / "enhanced.wav"
        try:
            await asyncio.to_thread(enhance_audio, raw_path, enhanced_path, enhance, AUDIO_STEP_TIMEOUT_SECONDS)
        except RuntimeError as exc:
            if "已終止該行程" in str(exc):
                raise RuntimeError(f"{exc}{timeout_hint}") from None
            raise

        _set_stage(job, "切割音檔中")
        chunks_dir = work_dir / "chunks"
        try:
            chunk_paths = await asyncio.to_thread(
                split_audio, enhanced_path, chunks_dir, MAX_CHUNK_SECONDS, AUDIO_STEP_TIMEOUT_SECONDS
            )
        except RuntimeError as exc:
            if "已終止該行程" in str(exc):
                raise RuntimeError(f"{exc}{timeout_hint}") from None
            raise
        job.update(total=len(chunk_paths))

        stt = GroqSttAdapter(api_key=GROQ_API_KEY)
        llm = LlmCorrectionService(api_key=GEMINI_API_KEY)

        all_segments = []
        context = ""
        time_offset = 0.0

        for idx, chunk_path in enumerate(chunk_paths):
            _set_stage(job, f"轉錄中 第{idx + 1}/{len(chunk_paths)}段", current=idx)
            raw_segments = await _run_with_timeout(
                stt.transcribe, chunk_path, context,
                timeout=API_CALL_TIMEOUT_SECONDS,
                timeout_message=f"第{idx + 1}段語音辨識超過{API_CALL_TIMEOUT_SECONDS // 60}分鐘沒有回應，可能是Groq服務異常或網路問題",
            )

            _set_stage(job, f"校正中 第{idx + 1}/{len(chunk_paths)}段")
            corrected = await _run_with_timeout(
                llm.correct_segments, raw_segments, context,
                timeout=API_CALL_TIMEOUT_SECONDS,
                timeout_message=f"第{idx + 1}段文字校正超過{API_CALL_TIMEOUT_SECONDS // 60}分鐘沒有回應，可能是Gemini服務異常或網路問題",
            )

            for seg in corrected:
                all_segments.append({
                    "start": round(seg["start"] + time_offset, 1),
                    "end": round(seg["end"] + time_offset, 1),
                    "raw_text": seg["text"],
                    "text": seg["corrected_text"],
                })

            if corrected:
                context = corrected[-1]["corrected_text"]
            time_offset += MAX_CHUNK_SECONDS
            job.update(current=idx + 1)

        _set_stage(job, "建立 Notion 會議摘要紀錄中")
        meeting_name = f"{Path(safe_filename).stem} ({date.today().isoformat()})"
        meeting_notion_page_id = await asyncio.to_thread(
            create_meeting_archive, meeting_name, date.today().isoformat(), STT_ENGINE_LABEL
        )

        job.clear()
        job.update({
            "status": "done",
            "meeting_id": meeting_id,
            "meeting_notion_page_id": meeting_notion_page_id,
            "segments": all_segments,
        })
    except Exception as exc:
        job.clear()
        job.update({"status": "error", "message": str(exc)})


@app.post("/api/correction")
async def submit_correction(
    wrong_text: str = Form(...),
    correct_text: str = Form(...),
    language: str = Form(...),
    meeting_id: str = Form(...),
    timestamp_range: str = Form(""),
    meeting_notion_page_id: str = Form(""),
):
    save_correction(wrong_text, correct_text, language, meeting_id, timestamp_range, meeting_notion_page_id)
    return {"status": "ok"}


@app.post("/api/finalize")
async def finalize_meeting(
    meeting_notion_page_id: str = Form(...),
    full_text: str = Form(...),
    meeting_id: str = Form(""),
):
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="缺少 GEMINI_API_KEY，請先在 backend/.env 設定")
    if not meeting_notion_page_id:
        raise HTTPException(status_code=400, detail="缺少 meeting_notion_page_id，這場會議在轉錄當下沒有成功建立 Notion 會議摘要頁面")
    if not full_text.strip():
        raise HTTPException(status_code=400, detail="逐字稿內容是空的，無法整理")

    summarizer = MeetingSummaryService(api_key=GEMINI_API_KEY)
    result = summarizer.summarize(full_text)

    # Google Drive 備份是 best-effort：沒設定或失敗都不影響 Notion 歸檔本身。
    audio_url = ""
    transcript_url = ""
    work_dir = UPLOAD_DIR / meeting_id if meeting_id else None
    if work_dir and work_dir.exists():
        raw_files = list(work_dir.glob("raw_*"))
        if raw_files:
            audio_url = upload_audio(raw_files[0], f"{meeting_id}_{raw_files[0].name}") or ""
    transcript_url = upload_transcript(full_text, f"{meeting_id or meeting_notion_page_id}_transcript.txt") or ""

    try:
        finalize_meeting_archive(
            meeting_notion_page_id,
            result["summary"],
            result["todos"],
            result["polished_text"],
            audio_url=audio_url,
            transcript_url=transcript_url,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"寫入 Notion 會議摘要失敗：{exc}")

    return {"status": "ok", "audio_url": audio_url, "transcript_url": transcript_url, **result}


@app.get("/api/terminology")
async def get_terminology():
    return load_terminology()


@app.post("/api/terminology")
async def post_terminology(
    term: str = Form(...),
    language: str = Form(...),
    category: str = Form(""),
    note: str = Form(""),
):
    add_terminology(term, language, category, note)
    return {"status": "ok"}
