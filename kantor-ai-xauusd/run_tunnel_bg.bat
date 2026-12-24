@echo off
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" "run_tunnel_daemon.py"
