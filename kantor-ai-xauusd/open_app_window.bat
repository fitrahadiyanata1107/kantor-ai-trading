@echo off
set "PROFILE_DIR=%~dp0.chrome_app_profile"
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --user-data-dir="%PROFILE_DIR%" --disable-gpu --disable-gpu-compositing --no-first-run --no-default-browser-check --app=http://127.0.0.1:8000 --window-size=540,960
