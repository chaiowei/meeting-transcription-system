"""
音訊前處理:音量正規化 + 降噪(ffmpeg 內建 filter),並將長檔切成固定長度片段。

降噪方案選擇(2026-07-11 與 Jerry 確認):
本機無獨立顯卡,DeepFilterNet 等 ML 降噪模型 CPU 推論會拖慢處理速度(參考 Phase 0
SenseVoice 測試經驗)。改採 ffmpeg 內建 filter(loudnorm 正規化 + afftdn 降噪),
速度是毫秒級,免額外模型下載。介面保留彈性,未來品質不足時可替換為 DeepFilterNet
而不影響呼叫端。
"""
import subprocess
from pathlib import Path

# encoding="utf-8" 顯式指定：不用 text=True，因為那會用系統預設編碼(Windows
# 中文系統是cp950)解碼ffmpeg輸出，遇到中文檔名等UTF-8內容會在subprocess內部
# 的讀取執行緒丟UnicodeDecodeError，導致communicate()卡住直到timeout介入，
# 表面上看起來像是「處理很慢/卡住」，實際上是編碼錯誤悶著頭沒有真正在跑。


def enhance_audio(input_path: Path, output_path: Path, denoise: bool = True, timeout: int | None = None) -> Path:
    """音量正規化 + (可選)降噪,輸出 16kHz 單聲道 wav,適合送 STT"""
    filters = ["loudnorm"]
    if denoise:
        filters.append("afftdn")

    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-af", ",".join(filters),
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(output_path),
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"ffmpeg 前處理超過{timeout}秒未完成，已終止該行程") from None
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg 前處理失敗: {result.stderr[-2000:]}")
    return output_path


def split_audio(input_path: Path, output_dir: Path, chunk_seconds: int, timeout: int | None = None) -> list[Path]:
    """將長音檔切成固定長度片段(供長檔案自動切段用),回傳依序排列的片段路徑"""
    output_dir.mkdir(parents=True, exist_ok=True)
    pattern = output_dir / "chunk_%04d.wav"

    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-f", "segment",
        "-segment_time", str(chunk_seconds),
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(pattern),
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"ffmpeg 切段超過{timeout}秒未完成，已終止該行程") from None
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg 切段失敗: {result.stderr[-2000:]}")

    return sorted(output_dir.glob("chunk_*.wav"))
