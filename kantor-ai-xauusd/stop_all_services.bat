@echo off
echo Menghentikan layanan FHFX (Server, Tunnel, OBS)...
schtasks /End /TN "FHFX_Tunnel" 2>nul
schtasks /End /TN "FHFX_Server" 2>nul
schtasks /End /TN "FHFX_OBS" 2>nul
taskkill /F /IM cloudflared.exe 2>nul
taskkill /F /IM obs64.exe 2>nul
echo Layanan dihentikan.
pause
