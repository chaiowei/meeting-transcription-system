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

# Groq 免費方案單檔上限25MB；輸出是16kHz單聲道16bit PCM WAV，約1.875MB/分鐘，
# 10分鐘約18.75MB，在安全範圍內。原本5分鐘一段切太細(2小時14分的錄音要切27段)，
# 段數越多、依序處理的次數越多、累積的網路來回時間越長；改成10分鐘大約可以砍半
# 段數。單段失敗有retry_utils的自動重試保護，不用再靠切更細來降低單次失敗的損失。
MAX_CHUNK_SECONDS = int(os.environ.get("MAX_CHUNK_SECONDS", 10 * 60))

# Render 會自動設定 RENDER=true，用來讓逾時錯誤訊息針對雲端/本機給不同建議。
IS_RENDER = os.environ.get("RENDER", "") == "true"
