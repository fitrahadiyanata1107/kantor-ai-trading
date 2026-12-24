@echo off
title Restart Hermes AI Trading Office (Port 8088)
echo [1/3] Menghentikan proses office_server.py lama (jika ada)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*office_server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 /nobreak >nul

echo [2/3] Menjalankan office_server.py di latar belakang...
wscript.exe "%~dp0run_office.vbs"
timeout /t 4 /nobreak >nul

echo [3/3] Mengecek status http://127.0.0.1:8088/api/health ...
powershell -NoProfile -Command "try { $r = Invoke-RestMethod 'http://127.0.0.1:8088/api/health' -TimeoutSec 5; Write-Host 'OK:' ($r | ConvertTo-Json -Compress) -ForegroundColor Green } catch { Write-Host 'GAGAL:' $_.Exception.Message -ForegroundColor Red; if (Test-Path '%~dp0office.log') { Get-Content '%~dp0office.log' -Tail 20 } }"
pause
