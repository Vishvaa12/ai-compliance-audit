#!/usr/bin/env bash
# One-command start for GitHub Codespaces (or any Linux box with Python 3).
set -euo pipefail

cd "$(dirname "$0")"

echo "==> Installing dependencies..."
python3 -m pip install --quiet --upgrade pip
python3 -m pip install --quiet -r requirements.txt

echo "==> Starting AI Compliance & Audit Management on http://0.0.0.0:8000"
echo "    Dashboard:  /        Swagger UI: /docs"
exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000
