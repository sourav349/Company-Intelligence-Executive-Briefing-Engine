#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

if [ ! -d "$ROOT_DIR/frontend/dist" ]; then
  echo "Building React frontend..."
  (cd "$ROOT_DIR/frontend" && npm install && npm run build)
fi

if [ ! -d "$ROOT_DIR/backend/.venv" ]; then
  echo "Creating Python virtual environment..."
  python3 -m venv "$ROOT_DIR/backend/.venv"
  "$ROOT_DIR/backend/.venv/bin/pip" install -r "$ROOT_DIR/backend/requirements.txt"
fi

echo "Starting Signal Stack at http://localhost:8000 ..."
cd "$ROOT_DIR/backend"
exec "$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port 8000
