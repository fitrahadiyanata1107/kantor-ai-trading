"""Senior Macro & Sentiment Analyst (@macro-analyst) data collector & briefing writer."""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
SHARED_DIR = BASE_DIR / "shared"
BRIEFING_PATH = SHARED_DIR / "macro_briefing.md"

FF_CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FNG_CRYPTO_URL = "https://api.alternative.me/fng/?limit=1"
CLEVELAND_FED_NOWCAST_URL = "https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting"

HIGH_IMPACT_KEYWORDS = ("fomc", "non-farm", "nfp", "cpi", "core pce", "interest rate", "fed", "gdp", "powell")


def _fetch_json(url: str, timeout: int = 8) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "HermesTradingOffice/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_yahoo_last(ticker: str, timeout: int = 6) -> dict[str, float] | None:
    """Fetch latest close & 1-day % change from Yahoo Finance public chart API."""
    try:
        import urllib.parse
        encoded = urllib.parse.quote(ticker, safe="")
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?interval=1d&range=5d"
        raw = _fetch_json(url, timeout=timeout)
        res = (raw.get("chart", {}).get("result") or [{}])[0]
        closes = [float(x) for x in ((res.get("indicators", {}).get("quote") or [{}])[0].get("close") or []) if x is not None]
        if not closes:
            return None
        last_v = closes[-1]
        prev_v = closes[-2] if len(closes) >= 2 else last_v
        chg = ((last_v - prev_v) / prev_v * 100.0) if prev_v else 0.0
        return {"value": round(last_v, 3), "change_pct": round(chg, 2)}
    except Exception:
        return None


def collect_inflation_macro_context() -> dict[str, Any]:
    """Intermarket rates/dollar/vol context + Cleveland Fed Inflation Nowcasting reference."""
    dxy = _fetch_yahoo_last("DX-Y.NYB")
    us10y = _fetch_yahoo_last("^TNX")
    us3m = _fetch_yahoo_last("^IRX")
    vix = _fetch_yahoo_last("^VIX")

    curve_10y_3m = None
    if us10y and us3m:
        curve_10y_3m = round(us10y["value"] - us3m["value"], 3)

    if us10y and dxy and us10y["change_pct"] > 1.0 and dxy["change_pct"] > 0.2:
        inflation_pressure = "HAWKISH_PRESSURE"
    elif us10y and dxy and us10y["change_pct"] < -1.0 and dxy["change_pct"] < -0.2:
        inflation_pressure = "DOVISH_RELIEF"
    else:
        inflation_pressure = "NEUTRAL"

    return {
        "nowcast_url": CLEVELAND_FED_NOWCAST_URL,
        "nowcast_note": "Cek manual CPI/Core CPI/PCE/Core PCE harian di Cleveland Fed Inflation Nowcasting (JS-rendered, tanpa REST API publik).",
        "inflation_pressure": inflation_pressure,
        "dxy": dxy,
        "us10y": us10y,
        "us3m": us3m,
        "curve_10y_3m": curve_10y_3m,
        "vix": vix,
    }


def collect_macro_state() -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    now_wib = now_utc + timedelta(hours=7)

    # 1. Crypto Fear & Greed
    fng_val = 50
    fng_label = "Neutral"
    try:
        fng_raw = _fetch_json(FNG_CRYPTO_URL, timeout=6)
        item = (fng_raw.get("data") or [{}])[0]
        fng_val = int(item.get("value", 50))
        fng_label = str(item.get("value_classification", "Neutral"))
    except Exception:
        pass

    # 2. Economic Calendar (next 24h & blackout check: -60m to +30m)
    upcoming_events: list[dict[str, Any]] = []
    halt_reason = ""
    caution_reason = ""
    try:
        cal = _fetch_json(FF_CALENDAR_URL, timeout=8)
        for ev in cal if isinstance(cal, list) else []:
            impact = str(ev.get("impact") or "").strip()
            country = str(ev.get("country") or "").strip().upper()
            if country != "USD" or impact not in ("High", "Medium"):
                continue
            date_str = str(ev.get("date") or "").strip()
            if not date_str:
                continue
            try:
                ev_dt = datetime.fromisoformat(date_str).astimezone(timezone.utc)
            except Exception:
                continue
            diff_min = (ev_dt - now_utc).total_seconds() / 60.0
            if -30 <= diff_min <= 1440:
                ev_wib = ev_dt + timedelta(hours=7)
                title = str(ev.get("title") or "").strip()
                upcoming_events.append({
                    "wib": ev_wib.strftime("%H:%M"),
                    "currency": country,
                    "title": title,
                    "forecast": str(ev.get("forecast") or "-"),
                    "previous": str(ev.get("previous") or "-"),
                    "impact": impact.upper(),
                    "diff_min": round(diff_min, 1),
                })
                if impact == "High" and -30 <= diff_min <= 60:
                    if any(k in title.lower() for k in HIGH_IMPACT_KEYWORDS):
                        halt_reason = f"{title} dalam {int(diff_min)} menit"
                    else:
                        caution_reason = f"High-Impact USD: {title} ({int(diff_min)}m)"
    except Exception:
        pass

    # Determine Regime & Sentiment
    if fng_val >= 60:
        regime = "RISK-ON"
        sentiment = "Bullish"
    elif fng_val <= 38:
        regime = "RISK-OFF"
        sentiment = "Bearish"
    else:
        regime = "TRANSISI"
        sentiment = "Netral"

    if halt_reason:
        permission = "HALT"
        sentiment = "High Volatility Warning"
        macro_rec = "Hindari entry sementara"
    elif caution_reason:
        permission = "CAUTION"
        macro_rec = "Aman untuk trading (kurangi lot 50%)"
    else:
        permission = "CLEAR TO TRADE"
        macro_rec = "Aman untuk trading"

    # 3. Intermarket Rates / Inflation Nowcasting Context (beyond ForexFactory & DXY)
    intermarket = collect_inflation_macro_context()

    catalysts = [
        f"Crypto Fear & Greed Index berada di {fng_val} ({fng_label}) -> rezim {regime}.",
        f"Jadwal USD penting 24 jam ke depan: {len(upcoming_events)} event terpantau.",
        halt_reason or caution_reason or "Tidak ada rilis FOMC/NFP/CPI dalam jendela blackout (-30m/+60m).",
        f"Tekanan Yield/USD ({intermarket['inflation_pressure']}): US10Y={intermarket['us10y']['value'] if intermarket['us10y'] else '-'}% | US3M={intermarket['us3m']['value'] if intermarket['us3m'] else '-'}% | Curve={intermarket['curve_10y_3m'] if intermarket['curve_10y_3m'] is not None else '-'}% | VIX={intermarket['vix']['value'] if intermarket['vix'] else '-'}.",
        f"Inflation Nowcasting (CPI/PCE): {CLEVELAND_FED_NOWCAST_URL}",
    ]

    result = {
        "timestamp_wib": now_wib.strftime("%Y-%m-%d %H:%M WIB"),
        "regime": regime,
        "sentiment": sentiment,
        "permission": permission,
        "macro_rec": macro_rec,
        "fng_value": fng_val,
        "fng_label": fng_label,
        "inflation_nowcast": intermarket,
        "upcoming_events": upcoming_events[:8],
        "catalysts": catalysts,
        "halt_reason": halt_reason or caution_reason,
    }
    write_macro_briefing(result)
    return result


def write_macro_briefing(data: dict[str, Any]) -> None:
    SHARED_DIR.mkdir(parents=True, exist_ok=True)
    rows = [
        f"| {e['wib']} | {e['currency']} | {e['title']} | {e['forecast']} | {e['previous']} | {e['impact']} |"
        for e in data.get("upcoming_events", [])
    ]
    if not rows:
        rows = ["| - | USD | Tidak ada rilis High/Medium USD dalam 24 jam | - | - | LOW |"]

    perm_line = (
        f"HALT (Stop Trading - {data['halt_reason']})"
        if data["permission"] == "HALT"
        else ("CAUTION (Kurangi Lot 50%)" if data["permission"] == "CAUTION" else "CLEAR TO TRADE")
    )

    inf = data.get("inflation_nowcast") or {}
    dxy_s = f"{inf['dxy']['value']} ({inf['dxy']['change_pct']:+.2f}%)" if inf.get("dxy") else "-"
    u10_s = f"{inf['us10y']['value']}% ({inf['us10y']['change_pct']:+.2f}%)" if inf.get("us10y") else "-"
    u3m_s = f"{inf['us3m']['value']}% ({inf['us3m']['change_pct']:+.2f}%)" if inf.get("us3m") else "-"
    vix_s = f"{inf['vix']['value']} ({inf['vix']['change_pct']:+.2f}%)" if inf.get("vix") else "-"

    md = "\n".join([
        "# MACRO & FUNDAMENTAL BRIEFING",
        f"- **Waktu Analisis:** {data['timestamp_wib']}",
        "- **Pair / Aset Utama:** XAUUSD / BTCUSD / USOIL",
        f"- **Rezim Pasar Global:** {data['regime']}",
        f"- **Bias Fundamental:** {data['sentiment'].upper()}",
        f"- **Status Izin Trading:** {perm_line}",
        "",
        "## 1. Peta Intermarket, Yield & Inflation Nowcasting",
        f"- **Indeks Sentimen (Fear & Greed):** {data['fng_value']} ({data['fng_label']}) -> *Interpretasi: {data['regime']}*",
        f"- **Tekanan Inflasi / Suku Bunga:** {inf.get('inflation_pressure', 'NEUTRAL')}",
        f"- **DXY:** {dxy_s} | **US10Y:** {u10_s} | **US3M:** {u3m_s} | **Spread 10Y-3M:** {inf.get('curve_10y_3m', '-')}% | **VIX:** {vix_s}",
        f"- **Cleveland Fed Inflation Nowcasting (CPI/Core CPI/PCE):** {inf.get('nowcast_url', CLEVELAND_FED_NOWCAST_URL)}",
        "- **Status Sentimen:** " + data["sentiment"],
        "- **Rekomendasi Makro:** " + data["macro_rec"],
        "",
        "## 2. Kalender Ekonomi & Katalis High-Impact (24 Jam Ke Depan)",
        "| Waktu (WIB) | Mata Uang / Sektor | Event / Rilis Data | Forecast | Previous | Potensi Dampak |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
        *rows,
        "",
        "## 3. Katalis Fundamental Utama (Key Drivers)",
        *[f"- {c}" for c in data.get("catalysts", [])],
        "",
        "## 4. Instruksi untuk Tim Teknis",
        f"- **Untuk `@quant-tech`:** {'Tahan setup baru hingga news selesai.' if data['permission'] == 'HALT' else 'Fokus konfirmasi M5/M15 searah struktur H4/D1.'}",
        f"- **Untuk `@risk-manager`:** {'Bekukan eksekusi sementara.' if data['permission'] == 'HALT' else ('Gunakan risiko 0.5%.' if data['permission'] == 'CAUTION' else 'Risiko maksimal 1% diizinkan.')}",
    ])
    BRIEFING_PATH.write_text(md, encoding="utf-8")


if __name__ == "__main__":
    print(json.dumps(collect_macro_state(), ensure_ascii=False, indent=2))
