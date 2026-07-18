#!/bin/sh
set -e

# GDRIVE_TOKEN_JSON: 從 Render 環境變數還原 Google Drive OAuth token 到磁碟。
# Render 免費方案磁碟是暫時性的，每次重啟都要重新寫入；本機互動授權
# (scripts/gdrive_auth_setup.py) 產生的 refresh token 長期有效，不用重新走一次瀏覽器授權。
if [ -n "$GDRIVE_TOKEN_JSON" ]; then
  mkdir -p data
  printf '%s' "$GDRIVE_TOKEN_JSON" > data/gdrive_token.json
fi

exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
