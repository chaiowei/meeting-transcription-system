"""一次性 Google Drive 授權設定。

用法（在 backend 資料夾底下執行）：
    venv\\Scripts\\python.exe scripts\\gdrive_auth_setup.py

會開啟瀏覽器讓你用 Google 帳號登入並同意授權，完成後把可重複使用的
token 存到 data/gdrive_token.json，之後後端程式就不用再互動登入。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from google_auth_oauthlib.flow import InstalledAppFlow

from app.config import GDRIVE_CREDENTIALS_FILE, GDRIVE_TOKEN_FILE

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def main():
    if not GDRIVE_CREDENTIALS_FILE.exists():
        print(f"找不到 {GDRIVE_CREDENTIALS_FILE}")
        print("請先到 Google Cloud Console 建立 OAuth 用戶端(類型選「桌面應用程式」)，")
        print("下載憑證 JSON，存成這個檔名。詳細步驟見 START.md。")
        return

    flow = InstalledAppFlow.from_client_secrets_file(str(GDRIVE_CREDENTIALS_FILE), SCOPES)
    creds = flow.run_local_server(port=0)
    GDRIVE_TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    print(f"授權完成，token 已存到 {GDRIVE_TOKEN_FILE}")
    print("現在可以正常使用「一鍵會後整理」，音檔與逐字稿會自動備份到你的 Google Drive。")


if __name__ == "__main__":
    main()
