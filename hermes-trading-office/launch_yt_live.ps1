$ErrorActionPreference = "Stop"

$ffmpeg = "C:\Users\Administrator\AppData\Local\hermes\tools\ffmpeg-9.0.1-win32-x64\bin\ffmpeg.exe"
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$musicUrl = "https://stream.zeno.fm/0r0xa792kwzuv"

Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host "  HFH 3D AI TRADING OFFICE - YOUTUBE LIVE (HORIZONTAL 16:9)" -ForegroundColor Cyan
Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host ""

if (-not (Test-Path $ffmpeg)) {
    Write-Host "[ERROR] ffmpeg.exe tidak ditemukan di: $ffmpeg" -ForegroundColor Red
    Read-Host "Tekan ENTER untuk keluar"
    exit 1
}
if (-not (Test-Path $chrome)) {
    Write-Host "[ERROR] chrome.exe tidak ditemukan di: $chrome" -ForegroundColor Red
    Read-Host "Tekan ENTER untuk keluar"
    exit 1
}

$keyH = Read-Host "Tempel YouTube Stream Key lalu tekan ENTER"
if ([string]::IsNullOrWhiteSpace($keyH)) {
    Write-Host "[ERROR] Stream Key kosong. Siaran dibatalkan." -ForegroundColor Red
    Read-Host "Tekan ENTER untuk keluar"
    exit 1
}

Write-Host ""
Write-Host "Membuka jendela Chrome HORIZONTAL (1280x720)..." -ForegroundColor Yellow
$profileDir = Join-Path $env:TEMP "hermes_yt_h"
Start-Process $chrome -ArgumentList @(
    "--user-data-dir=$profileDir",
    "--app=http://127.0.0.1:8088/",
    "--window-size=1280,720",
    "--window-position=0,0"
)

$hwndH = $null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    $procs = Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.CommandLine -like "*hermes_yt_h*" }
    foreach ($p in $procs) {
        $gp = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
        if ($gp -and $gp.MainWindowHandle -ne 0 -and $gp.MainWindowTitle -like "*Hermes 3D*") {
            $hwndH = '0x{0:x}' -f $gp.MainWindowHandle.ToInt64()
            break
        }
    }
    if ($hwndH) { break }
}

if (-not $hwndH) {
    Write-Host "[ERROR] Jendela Chrome tidak ditemukan." -ForegroundColor Red
    Read-Host "Tekan ENTER untuk keluar"
    exit 1
}

Write-Host "Jendela siap (HWND=$hwndH). Memulai siaran YouTube Live..." -ForegroundColor Green
$vfH = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:black"
& $ffmpeg -f gdigrab -framerate 24 -i "hwnd=$hwndH" -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -i $musicUrl -map 0:v -map 1:a -vf $vfH -c:v libx264 -preset veryfast -b:v 2500k -minrate 2500k -maxrate 2500k -bufsize 5000k -x264-params "nal-hrd=cbr:force-cfr=1" -pix_fmt yuv420p -g 48 -c:a aac -b:a 128k -af "volume=0.45" -f flv "rtmp://a.rtmp.youtube.com/live2/$keyH"

Read-Host "Siaran berhenti. Tekan ENTER untuk keluar"
