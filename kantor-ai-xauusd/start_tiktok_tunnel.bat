@echo off
cd /d "%~dp0"
echo Memulai Cloudflare HTTPS Tunnel untuk TikTok LIVE Studio...
echo Salin link https://....trycloudflare.com yang muncul di bawah ini ke TikTok LIVE Studio (Add Source -> Link):
echo.
"C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://127.0.0.1:8000
pause
