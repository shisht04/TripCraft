#!/bin/sh
# TripCraft: start the app on http://127.0.0.1:8000
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt
.venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port 8000
