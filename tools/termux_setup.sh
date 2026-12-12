#!/data/data/com.termux/files/usr/bin/bash
set -e
pkg update -y
pkg install -y python ffmpeg git termux-api openssl
termux-wake-lock
cd "$(dirname "$0")/.."
pip install -r backend/requirements.txt
[ -f backend/.env ] || cp backend/.env.example backend/.env
python -c "from cryptography.fernet import Fernet;print('FERNET_KEY='+Fernet.generate_key().decode())" >> backend/.env
echo "edite backend/.env e rode tools/termux_run.sh"
