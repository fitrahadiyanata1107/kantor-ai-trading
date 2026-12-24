# Kantor AI Trading (`kantor-ai-trading`)

Repository pribadi berisi ekosistem **AI Trading Office**, **Aplikasi Android Monitoring & Eksekusi**, dan **Otomasi Konten Affiliate**.

## Struktur Project

1. **`hermes-trading-office/`** — **3D AI Trading Office & MT5 Engine**
   - Dashboard web 3D interaktif (`Three.js`) dengan 9 AI Agent simetris (`CIO` + `Macro`, `Quant`, `Risk CRO`, `Exec`, `Portfolio`, `Inst Flow`, `Backtest`, `F&O`), mode Siang/Malam otomatis (WIB), dan integrasi **Continual Market Learning** (`continual_market_learner.py`).
   - **Strategi 1 (`HFH-CIO`):** Lot `1.0`, minimal konfluensi `6/6`, open 2 posisi (`TP1` & `TP2`), proteksi SL otomatis ke zona aman saat TP1 hit & ke TP1 saat lewat 50 pips.
   - **Strategi 2 (`HFH-SCALP`):** Scalping M1, lot `0.1`, minimal konfluensi `5/5`, max 4 posisi/pair, trailing stop step `10 pips`, tiered TP (`100p / 150p / 200p` close 1 posisi, sisakan 1 posisi trailing), serta close dini saat masuk area liquidity + penolakan.
   - **Risk CRO:** Max Daily Drawdown `50%`, Target Daily Profit AI `$250/hari`, rekap otomatis WhatsApp (`06:00` & `18:00 WIB`), dan dukungan YouTube Live (`launch_yt_live.ps1` / `start_youtube_live.bat`).

2. **`hfh-android/`** — **Aplikasi Android HFH Trading Office**
   - Monitoring realtime Balance, Equity, PnL, Macro Analyst, Signal HUD 3 Kolom (`XAUUSD`, `BTCUSD`, `USOIL`), WebView 3D Office, dan **Instant Execution HUD**.
   - **Home Screen Widget (`HfhWidgetProvider`):** Widget transparan sudut melengkung (`20dp`), sinkron 24/7, menampilkan Balance/Equity/PnL (warna biru profit / merah loss), Open Orders, Rekap Harian (`Dibuka | TP | BE | SL`), dan Signal HUD 3 Kolom.

3. **`kantor-ai-xauusd/`** & **`aifh-android/`** — Versi awal & pendamping sistem trading AI.

4. **`indonesia-ecommerce-cuan/`** — Otomasi riset produk & konten affiliate (`ProdukCuan`).
