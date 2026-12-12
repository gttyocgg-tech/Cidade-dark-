#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")/../backend"
termux-wake-lock
set -a
. ./.env
set +a
exec uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
