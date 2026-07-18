"""Google Drive backup: uploads raw audio + transcript, returns view links.

Best-effort like notion_store: if credentials/token are missing or the API
call fails, functions return None so /api/finalize can still succeed —
the meeting stays archived in Notion either way, just without the backup
links filled in.

Files are uploaded to Jerry's own Drive (drive.file scope: this app can only
see files it created) and are NOT made publicly shared — only the owner can
open the returned link, matching the sensitivity of company meeting content.
"""
import io
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload

from app.config import GDRIVE_FOLDER_ID, GDRIVE_TOKEN_FILE

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def _get_service():
    if not GDRIVE_TOKEN_FILE.exists():
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(GDRIVE_TOKEN_FILE), SCOPES)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            GDRIVE_TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        return build("drive", "v3", credentials=creds)
    except Exception as exc:
        print(f"[google_drive_store] 無法建立 Drive 連線，已忽略：{exc}")
        return None


def _create_and_get_link(service, metadata: dict, media) -> str | None:
    file = service.files().create(body=metadata, media_body=media, fields="id, webViewLink").execute()
    return file.get("webViewLink")


def upload_audio(local_path: Path, drive_filename: str) -> str | None:
    service = _get_service()
    if not service:
        return None
    try:
        metadata = {"name": drive_filename}
        if GDRIVE_FOLDER_ID:
            metadata["parents"] = [GDRIVE_FOLDER_ID]
        media = MediaFileUpload(str(local_path), resumable=False)
        return _create_and_get_link(service, metadata, media)
    except Exception as exc:
        print(f"[google_drive_store] 上傳音檔失敗，已忽略：{exc}")
        return None


def upload_transcript(text: str, drive_filename: str) -> str | None:
    service = _get_service()
    if not service:
        return None
    try:
        metadata = {"name": drive_filename}
        if GDRIVE_FOLDER_ID:
            metadata["parents"] = [GDRIVE_FOLDER_ID]
        media = MediaIoBaseUpload(io.BytesIO(text.encode("utf-8")), mimetype="text/plain", resumable=False)
        return _create_and_get_link(service, metadata, media)
    except Exception as exc:
        print(f"[google_drive_store] 上傳逐字稿失敗，已忽略：{exc}")
        return None
