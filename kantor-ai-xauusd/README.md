# FHFX — Kantor AI Agent XAUUSD (9:16 • M5 & M15)

Aplikasi web full-stack beresolusi vertikal **9:16 (1080x1920)** bertema *Kantor AI Agent* untuk **FHFX** — analisis dan monitoring trading **XAUUSD** menggunakan timeframe **M15** (Bias & Zona OB/FVG) dan **M5** (Liquidity Sweep & MSS) secara real-time, siap disiarkan melalui OBS Studio / TikTok LIVE Studio (`hadiyanatafitra@gmail.com`).

## Struktur Proyek
- `backend/main.py` — Server FastAPI + WebSocket (`/ws`) + static frontend
- `backend/agents.py` — 4 agen asinkron (`ANALIS`, `PEMBURU`, `SATPAM`, `BOS`) + integrasi Gemini API (`google-genai`)
- `backend/market_data.py` — Provider data MT5 dengan fallback otomatis ke mode simulasi + kalender berita Forex Factory (`aiohttp`)
- `frontend/index.html`, `frontend/style.css`, `frontend/office_canvas.js` — Kanvas ruang kantor isometrik prosedural + panel checklist 6 syarat entry
- `.env` / `.env.example` — Konfigurasi `SIMULATION_MODE`, `GEMINI_API_KEY`, dan kredensial MT5

## Cara Menjalankan
1. Pastikan file `.env` sudah terisi (default sudah aktif `SIMULATION_MODE=true`).
   - Jika ingin mengaktifkan komentar AI live dari Gemini, isi `GEMINI_API_KEY` di `.env`.
   - Jika dijalankan di VPS Windows bersama terminal MetaTrader 5, ubah `SIMULATION_MODE=false` dan isi kredensial MT5 bila perlu.
2. Jalankan server:
   - Klik ganda `start.bat`, **atau** jalankan dari terminal:
     ```powershell
     .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
     ```
3. Buka browser ke `http://localhost:8000`.

## Pengaturan OBS Studio (TikTok Live)
1. Atur **Base (Canvas) Resolution** & **Output (Scaled) Resolution** di OBS ke `1080x1920`.
2. Tambahkan sumber **Browser** dengan URL `http://localhost:8000`, Width `1080`, Height `1920`.
