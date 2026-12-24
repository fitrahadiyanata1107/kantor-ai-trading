@echo off
echo Menjalankan seluruh layanan FHFX di background (independen dari Antigravity)...
schtasks /Run /TN "FHFX_Server"
timeout /t 2 /nobreak >nul
schtasks /Run /TN "FHFX_Tunnel"
schtasks /Run /TN "FHFX_OBS"
echo Selesai. Semua proses berjalan di background.
pause
