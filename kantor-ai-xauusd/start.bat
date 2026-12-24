@echo off
cd /d "%~dp0"
echo Menjalankan Kantor AI Agent XAUUSD di http://localhost:8000 ...
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
