import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
NOTION_API_TOKEN = os.environ.get("NOTION_API_TOKEN", "")
NOTION_DB_MEETINGS = os.environ.get("NOTION_DB_MEETINGS", "")
NOTION_DB_CORRECTIONS = os.environ.get("NOTION_DB_CORRECTIONS", "")
NOTION_DB_TERMINOLOGY = os.environ.get("NOTION_DB_TERMINOLOGY", "")

DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

# Google Drive 備份(規格書 §6.2/§7)：credentials.json 由 Jerry 從 Google Cloud Console 下載，
# token.json 由 scripts/gdrive_auth_setup.py 一次性互動登入後產生。兩者缺一就靜默停用備份功能。
GDRIVE_CREDENTIALS_FILE = DATA_DIR / "gdrive_credentials.json"
GDRIVE_TOKEN_FILE = DATA_DIR / "gdrive_token.json"
GDRIVE_FOLDER_ID = os.environ.get("GDRIVE_FOLDER_ID", "")

TERMINOLOGY_FILE = DATA_DIR / "terminology.json"
CORRECTIONS_FILE = DATA_DIR / "corrections_log.json"

# Keep chunks comfortably under Groq's upload limit and small enough for retrying.
MAX_CHUNK_SECONDS = int(os.environ.get("MAX_CHUNK_SECONDS", 5 * 60))

# Render 會自動設定 RENDER=true，用來讓逾時錯誤訊息針對雲端/本機給不同建議。
IS_RENDER = os.environ.get("RENDER", "") == "true"
