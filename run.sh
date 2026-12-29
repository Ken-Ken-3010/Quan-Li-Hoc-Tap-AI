#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "=============================================================="
echo "   TRẠM QUẢN LÍ HỌC TẬP & DỰ ÁN AI (GEMINI FREE AGENT)"
echo "=============================================================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "[X] Vui lòng cài đặt Python 3.10+ trước khi chạy."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "[1/3] Đang khởi tạo môi trường ảo .venv..."
  python3 -m venv .venv
fi

if ! .venv/bin/python -c "import fastapi, uvicorn, yt_dlp" >/dev/null 2>&1; then
  echo "[2/3] Đang cài đặt thư viện..."
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

echo "[3/3] Đang mở http://localhost:8000 ..."
(sleep 2 && (xdg-open "http://localhost:8000" >/dev/null 2>&1 || open "http://localhost:8000" >/dev/null 2>&1 || true)) &

exec .venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
