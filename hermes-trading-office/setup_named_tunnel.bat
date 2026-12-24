@echo off
setlocal enabledelayedexpansion
title Setup Cloudflare Named Tunnel - Kantor AI Trading Office

set "CF_EXE=C:\Program Files (x86)\cloudflared\cloudflared.exe"
if not exist "%CF_EXE%" set "CF_EXE=cloudflared"

set "TUNNEL_NAME=kantor-ai-office"
set "CF_DIR=%USERPROFILE%\.cloudflared"
set "CONFIG_PATH=%CF_DIR%\config.yml"

echo ========================================================
echo   SETUP CLOUDFLARE NAMED TUNNEL (DOMAIN TETAP)
echo ========================================================
echo.
set /p "HOSTNAME=Masukkan domain/subdomain tetap Anda (contoh: office.domainanda.com): "
if "%HOSTNAME%"=="" (
    echo [ERROR] Hostname tidak boleh kosong.
    pause
    exit /b 1
)

echo.
echo [1/4] Login ke akun Cloudflare (browser akan terbuka)...
"%CF_EXE%" tunnel login
if errorlevel 1 (
    echo [ERROR] Login Cloudflare gagal.
    pause
    exit /b 1
)

echo.
echo [2/4] Membuat tunnel bernama '%TUNNEL_NAME%'...
"%CF_EXE%" tunnel create %TUNNEL_NAME%

for /f "tokens=1" %%i in ('"%CF_EXE%" tunnel list ^| findstr /i "%TUNNEL_NAME%"') do (
    set "TUNNEL_ID=%%i"
)

if "%TUNNEL_ID%"=="" (
    echo [ERROR] Gagal membaca TUNNEL_ID untuk %TUNNEL_NAME%.
    pause
    exit /b 1
)
echo TUNNEL_ID terdeteksi: %TUNNEL_ID%

echo.
echo [3/4] Menghubungkan DNS %HOSTNAME% ke tunnel %TUNNEL_NAME%...
"%CF_EXE%" tunnel route dns %TUNNEL_NAME% %HOSTNAME%

echo.
echo [4/4] Menulis konfigurasi ke %CONFIG_PATH% ...
if not exist "%CF_DIR%" mkdir "%CF_DIR%"
(
    echo tunnel: %TUNNEL_ID%
    echo credentials-file: %CF_DIR%\%TUNNEL_ID%.json
    echo.
    echo ingress:
    echo   - hostname: %HOSTNAME%
    echo     service: http://127.0.0.1:8088
    echo   - service: http_status:404
) > "%CONFIG_PATH%"

echo.
echo ========================================================
echo   SELESAI!
echo   URL tetap Anda: https://%HOSTNAME%
echo.
echo   Langkah selanjutnya:
echo   1. Masukkan https://%HOSTNAME% di Pengaturan aplikasi Android (ikon gear).
echo   2. Jalankan run_tunnel.vbs (otomatis memakai Named Tunnel).
echo   3. (Opsional) Pasang auto-start saat VPS reboot dengan menjalankan
echo      Command Prompt (Admin):
echo      "%CF_EXE%" service install
echo ========================================================
pause
