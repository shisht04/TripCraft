@echo off
REM TripCraft: start the app on http://127.0.0.1:8000
cd /d %~dp0
if not exist .venv (
  python -m venv .venv
)
.venv\Scripts\pip install -q -r requirements.txt
.venv\Scripts\uvicorn backend.app:app --host 127.0.0.1 --port 8000
