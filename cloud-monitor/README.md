# HFH Cloud AI Monitor (Opsi 3 — Tanpa VPS)

Mode **Monitoring & Analisis 24/7** berbasis **GitHub Actions + GitHub Pages** sehingga dashboard tetap aktif meskipun VPS mati.

## Struktur File
- `cloud-monitor/fetch_and_analyze.py` — Script Python murni (stdlib only) yang mengambil data pasar publik dari Yahoo Finance, menghitung EMA 20/50/200, RSI 14, ATR 14, skor konfluensi `0/6–6/6` (`XAUUSD`, `BTCUSD`, `USOIL`), dan sentimen makro (`DXY`, `US10Y`, `VIX`, `SPX`).
- `.github/workflows/cloud-monitor.yml` — Workflow otomatis yang berjalan setiap **15 menit** dan menyimpan hasil ke `docs/data/market_state.json` & `docs/data/history.json`.
- `docs/` — Dashboard statis **GitHub Pages** (mobile-first + grafik candlestick Canvas + checklist 6/6 + makro + riwayat sinkronisasi).

## Cara Mengaktifkan di GitHub
1. Push perubahan ke branch `main`.
2. Buka repo GitHub → **Settings → Pages**.
3. Pada **Build and deployment → Source**, pilih **Deploy from a branch**.
4. Pilih branch **`main`** dan folder **`/docs`**, lalu klik **Save**.
5. Buka tab **Actions → HFH Cloud AI Monitor → Run workflow** untuk sinkronisasi pertama.
6. *(Opsional)* Untuk notifikasi Telegram saat konfluensi `>= 5/6`:
   - Buka **Settings → Secrets and variables → Actions → New repository secret**.
   - Tambahkan `TELEGRAM_BOT_TOKEN` dan `TELEGRAM_CHAT_ID`.

## Batasan
- Mode ini **hanya monitoring & analisis** (tidak mengeksekusi order MT5).
- Data `XAUUSD` menggunakan proxy futures `GC=F` dan `USOIL` menggunakan `CL=F` dari Yahoo Finance.
- Untuk eksekusi order Exness MT5 otomatis, tetap gunakan VPS Windows (`hermes-trading-office/`).
