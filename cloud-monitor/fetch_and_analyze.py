#!/usr/bin/env python3
"""
HFH // Cloud AI Trading Monitor (Option 3: Serverless GitHub Actions + Pages)
- Fetches public OHLCV data from Yahoo Finance (no API key required).
- Computes multi-timeframe indicators (EMA20/50/200, RSI14, ATR14) & 6-point confluence.
- Emits docs/data/market_state.json & docs/data/history.json for GitHub Pages.
- Optional Telegram alert via TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID env vars.
- Monitoring & analysis only (no live MT5 execution).
"""

from __future__ import annotations

import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "docs" / "data"
STATE_PATH = DATA_DIR / "market_state.json"
MOBILE_STATE_PATH = DATA_DIR / "mobile_state.json"
HISTORY_PATH = DATA_DIR / "history.json"

WIB = timezone(timedelta(hours=7))
USER_AGENT = "Mozilla/5.0 (compatible; HFH-Cloud-Monitor/1.0)"

SYMBOLS = [
    {"key": "XAUUSD", "yahoo": "GC=F", "label": "Gold (COMEX Futures Proxy)", "digits": 2, "pip_size": 0.1},
    {"key": "BTCUSD", "yahoo": "BTC-USD", "label": "Bitcoin / USD", "digits": 2, "pip_size": 1.0},
    {"key": "USOIL", "yahoo": "CL=F", "label": "WTI Crude Oil (Futures Proxy)", "digits": 2, "pip_size": 0.01},
]

MACRO_SYMBOLS = [
    {"key": "DXY", "yahoo": "DX-Y.NYB", "label": "US Dollar Index"},
    {"key": "US10Y", "yahoo": "^TNX", "label": "US 10Y Yield"},
    {"key": "VIX", "yahoo": "^VIX", "label": "Volatility Index"},
    {"key": "SPX", "yahoo": "^GSPC", "label": "S&P 500"},
]

MAX_HISTORY = 96


def fetch_yahoo_chart(ticker: str, interval: str = "15m", rng: str = "5d") -> list[dict[str, Any]]:
    """Fetch OHLCV candles from Yahoo Finance public v8 chart endpoint."""
    encoded = urllib.parse.quote(ticker, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?interval={interval}&range={rng}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    results = payload.get("chart", {}).get("result") or []
    if not results:
        raise RuntimeError(f"No Yahoo Finance data for {ticker} ({interval}/{rng})")

    result = results[0]
    timestamps = result.get("timestamp") or []
    quote = (result.get("indicators", {}).get("quote") or [{}])[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    candles: list[dict[str, Any]] = []
    for i, ts in enumerate(timestamps):
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        v = volumes[i] if i < len(volumes) else 0
        if o is None or h is None or l is None or c is None:
            continue
        if any(math.isnan(float(x)) for x in (o, h, l, c)):
            continue
        candles.append({
            "t": int(ts),
            "o": float(o),
            "h": float(h),
            "l": float(l),
            "c": float(c),
            "v": float(v or 0),
        })
    return candles


def ema_series(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out = [values[0]]
    for val in values[1:]:
        out.append(val * k + out[-1] * (1.0 - k))
    return out


def rsi_last(values: list[float], period: int = 14) -> float:
    if len(values) < period + 1:
        return 50.0
    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, period + 1):
        delta = values[i] - values[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    for i in range(period + 1, len(values)):
        delta = values[i] - values[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(delta, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-delta, 0.0)) / period
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def atr_last(candles: list[dict[str, Any]], period: int = 14) -> float:
    if len(candles) < 2:
        return 0.0
    trs: list[float] = []
    for i in range(1, len(candles)):
        cur = candles[i]
        prev_c = candles[i - 1]["c"]
        tr = max(cur["h"] - cur["l"], abs(cur["h"] - prev_c), abs(cur["l"] - prev_c))
        trs.append(tr)
    if len(trs) < period:
        return sum(trs) / max(len(trs), 1)
    atr = sum(trs[:period]) / period
    for tr in trs[period:]:
        atr = (atr * (period - 1) + tr) / period
    return atr


def analyze_timeframe(candles: list[dict[str, Any]], digits: int) -> dict[str, Any]:
    if len(candles) < 25:
        return {
            "ready": False,
            "bias": "NEUTRAL",
            "close": 0.0,
            "ema20": 0.0,
            "ema50": 0.0,
            "ema200": 0.0,
            "rsi14": 50.0,
            "atr14": 0.0,
            "swing_high": 0.0,
            "swing_low": 0.0,
        }
    closes = [c["c"] for c in candles]
    e20 = ema_series(closes, 20)[-1]
    e50 = ema_series(closes, 50)[-1]
    e200 = ema_series(closes, min(200, len(closes)))[-1]
    rsi = rsi_last(closes, 14)
    atr = atr_last(candles, 14)
    window = candles[-20:]
    swing_high = max(c["h"] for c in window)
    swing_low = min(c["l"] for c in window)
    close = closes[-1]

    if close > e20 and e20 >= e50:
        bias = "BULLISH"
    elif close < e20 and e20 <= e50:
        bias = "BEARISH"
    else:
        bias = "NEUTRAL"

    return {
        "ready": True,
        "bias": bias,
        "close": round(close, digits),
        "ema20": round(e20, digits),
        "ema50": round(e50, digits),
        "ema200": round(e200, digits),
        "rsi14": round(rsi, 1),
        "atr14": round(atr, digits),
        "swing_high": round(swing_high, digits),
        "swing_low": round(swing_low, digits),
    }


def analyze_symbol(spec: dict[str, Any]) -> dict[str, Any]:
    key = spec["key"]
    ticker = spec["yahoo"]
    digits = spec["digits"]

    try:
        m15_raw = fetch_yahoo_chart(ticker, interval="15m", rng="5d")
        h1_raw = fetch_yahoo_chart(ticker, interval="1h", rng="1mo")
        d1_raw = fetch_yahoo_chart(ticker, interval="1d", rng="6mo")
    except Exception as exc:
        return {
            "symbol": key,
            "source_ticker": ticker,
            "label": spec["label"],
            "status": "ERROR",
            "error": str(exc),
            "price": None,
            "change_pct": 0.0,
            "signal": "WAIT",
            "score": 0,
            "max_score": 6,
            "bias": "NEUTRAL",
            "timeframes": {},
            "factors": [],
            "plan": None,
            "candles": [],
        }

    m15 = analyze_timeframe(m15_raw, digits)
    h1 = analyze_timeframe(h1_raw, digits)
    d1 = analyze_timeframe(d1_raw, digits)

    price = m15_raw[-1]["c"] if m15_raw else (h1_raw[-1]["c"] if h1_raw else 0.0)
    prev_close = d1_raw[-2]["c"] if len(d1_raw) >= 2 else price
    change_pct = ((price - prev_close) / prev_close * 100.0) if prev_close else 0.0

    # 6-point confluence checks (symmetric BULL vs BEAR scoring)
    bull_checks = [
        ("D1 Trend (Price > EMA50)", d1["ready"] and d1["close"] > d1["ema50"]),
        ("H1 Structure (EMA20 > EMA50)", h1["ready"] and h1["ema20"] > h1["ema50"]),
        ("H1 Momentum (Close > EMA20)", h1["ready"] and h1["close"] > h1["ema20"]),
        ("M15 Alignment (BULLISH)", m15["ready"] and m15["bias"] == "BULLISH"),
        ("M15 RSI Healthy (45–72)", m15["ready"] and 45.0 <= m15["rsi14"] <= 72.0),
        ("H1 RSI Supportive (45–70)", h1["ready"] and 45.0 <= h1["rsi14"] <= 70.0),
    ]
    bear_checks = [
        ("D1 Trend (Price < EMA50)", d1["ready"] and d1["close"] < d1["ema50"]),
        ("H1 Structure (EMA20 < EMA50)", h1["ready"] and h1["ema20"] < h1["ema50"]),
        ("H1 Momentum (Close < EMA20)", h1["ready"] and h1["close"] < h1["ema20"]),
        ("M15 Alignment (BEARISH)", m15["ready"] and m15["bias"] == "BEARISH"),
        ("M15 RSI Healthy (28–55)", m15["ready"] and 28.0 <= m15["rsi14"] <= 55.0),
        ("H1 RSI Supportive (30–55)", h1["ready"] and 30.0 <= h1["rsi14"] <= 55.0),
    ]

    bull_score = sum(1 for _, ok in bull_checks if ok)
    bear_score = sum(1 for _, ok in bear_checks if ok)

    if bull_score > bear_score:
        bias = "BULLISH"
        score = bull_score
        factors = [{"name": name, "passed": ok, "side": "BUY"} for name, ok in bull_checks]
        signal = "BUY" if score >= 5 else "WAIT"
    elif bear_score > bull_score:
        bias = "BEARISH"
        score = bear_score
        factors = [{"name": name, "passed": ok, "side": "SELL"} for name, ok in bear_checks]
        signal = "SELL" if score >= 5 else "WAIT"
    else:
        bias = "NEUTRAL"
        score = bull_score
        factors = [{"name": name, "passed": ok, "side": "NEUTRAL"} for name, ok in bull_checks]
        signal = "WAIT"

    atr = h1["atr14"] if h1["atr14"] > 0 else m15["atr14"]
    sl_dist = max(atr * 1.25, price * 0.002)
    if bias == "BEARISH":
        sl = round(price + sl_dist, digits)
        tp1 = round(price - sl_dist * 1.5, digits)
        tp2 = round(price - sl_dist * 2.5, digits)
    else:
        sl = round(price - sl_dist, digits)
        tp1 = round(price + sl_dist * 1.5, digits)
        tp2 = round(price + sl_dist * 2.5, digits)

    # Trim candles to last 60 M15 bars with EMA20/50 for lightweight frontend chart
    closes_all = [c["c"] for c in m15_raw]
    e20_all = ema_series(closes_all, 20)
    e50_all = ema_series(closes_all, 50)
    start_idx = max(0, len(m15_raw) - 60)
    candles_out = []
    for i in range(start_idx, len(m15_raw)):
        c = m15_raw[i]
        candles_out.append({
            "t": c["t"],
            "o": round(c["o"], digits),
            "h": round(c["h"], digits),
            "l": round(c["l"], digits),
            "c": round(c["c"], digits),
            "e20": round(e20_all[i], digits),
            "e50": round(e50_all[i], digits),
        })

    return {
        "symbol": key,
        "source_ticker": ticker,
        "label": spec["label"],
        "status": "OK",
        "price": round(price, digits),
        "change_pct": round(change_pct, 2),
        "signal": signal,
        "score": score,
        "max_score": 6,
        "bull_score": bull_score,
        "bear_score": bear_score,
        "bias": bias,
        "timeframes": {"M15": m15, "H1": h1, "D1": d1},
        "factors": factors,
        "plan": {
            "side": "SELL" if bias == "BEARISH" else "BUY",
            "entry": round(price, digits),
            "sl": sl,
            "tp1": tp1,
            "tp2": tp2,
            "rr_tp1": 1.5,
            "rr_tp2": 2.5,
        },
        "candles": candles_out,
    }


def fetch_macro() -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    lookup: dict[str, float] = {}
    for m in MACRO_SYMBOLS:
        try:
            bars = fetch_yahoo_chart(m["yahoo"], interval="1d", rng="1mo")
            if not bars:
                raise RuntimeError("empty")
            last_c = bars[-1]["c"]
            prev_c = bars[-2]["c"] if len(bars) >= 2 else last_c
            chg_pct = ((last_c - prev_c) / prev_c * 100.0) if prev_c else 0.0
            lookup[m["key"]] = chg_pct
            items.append({
                "key": m["key"],
                "label": m["label"],
                "value": round(last_c, 2),
                "change_pct": round(chg_pct, 2),
                "status": "OK",
            })
        except Exception as exc:
            items.append({
                "key": m["key"],
                "label": m["label"],
                "value": None,
                "change_pct": 0.0,
                "status": "ERROR",
                "error": str(exc),
            })

    vix_chg = lookup.get("VIX", 0.0)
    spx_chg = lookup.get("SPX", 0.0)
    dxy_chg = lookup.get("DXY", 0.0)
    if spx_chg > 0.25 and vix_chg < 0:
        regime = "RISK_ON"
        summary = "S&P 500 menguat dengan VIX turun — sentimen pasar cenderung Risk-On."
    elif spx_chg < -0.35 or vix_chg > 5.0:
        regime = "RISK_OFF"
        summary = "Tekanan saham / lonjakan VIX terdeteksi — sentimen pasar cenderung Risk-Off."
    else:
        regime = "NEUTRAL"
        summary = f"Pasar relatif netral (DXY {dxy_chg:+.2f}%, S&P 500 {spx_chg:+.2f}%, VIX {vix_chg:+.2f}%)."

    return {"regime": regime, "summary": summary, "indicators": items}


def load_history() -> list[dict[str, Any]]:
    if not HISTORY_PATH.exists():
        return []
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def maybe_send_telegram(state: dict[str, Any]) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return

    high_conv = [s for s in state["symbols"] if s.get("status") == "OK" and s.get("score", 0) >= 5 and s.get("signal") in ("BUY", "SELL")]
    if not high_conv:
        return

    lines = [
        f"HFH Cloud AI Monitor ({state['updated_wib']})",
        f"Regime: {state['macro']['regime']}",
        "",
    ]
    for s in high_conv:
        p = s["plan"]
        lines.append(
            f"{s['symbol']}: {s['signal']} ({s['score']}/6) @ {s['price']} | "
            f"SL {p['sl']} | TP1 {p['tp1']} | TP2 {p['tp2']}"
        )
    lines.append("")
    lines.append("Mode: Monitoring only (tanpa eksekusi MT5).")
    text = "\n".join(lines)

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
    except Exception as exc:
        print(f"[WARN] Telegram notification failed: {exc}", file=sys.stderr)


def build_agents_status(symbols: list[dict[str, Any]], macro: dict[str, Any]) -> list[dict[str, str]]:
    """Derive 9 AI Office agent statuses strictly from live fetched data (no fake MT5 state)."""
    ok_syms = [s for s in symbols if s.get("status") == "OK"]
    active_signals = [s for s in ok_syms if s.get("signal") in ("BUY", "SELL")]
    best = max(ok_syms, key=lambda x: x.get("score", 0), default=None)

    if active_signals:
        cio_state = "SIGNAL"
        cio_msg = ", ".join(f"{s['symbol']} {s['signal']} ({s['score']}/6)" for s in active_signals)
    elif best:
        cio_state = "STANDBY"
        cio_msg = f"Terkuat: {best['symbol']} {best['bias']} ({best['score']}/6) — tunggu >=5/6"
    else:
        cio_state = "ERROR"
        cio_msg = "Data pasar belum tersedia"

    regime = macro.get("regime", "NEUTRAL")
    macro_state = "ACTIVE" if regime != "NEUTRAL" else "STANDBY"
    quant_msg = " | ".join(f"{s['symbol']} {s['score']}/6" for s in ok_syms) or "-"
    high_vol = [m for m in macro.get("indicators", []) if m.get("key") == "VIX" and abs(m.get("change_pct", 0)) >= 5.0]
    risk_state = "CAUTION" if (regime == "RISK_OFF" or high_vol) else "OK"
    risk_msg = "Volatilitas meningkat — selektif" if risk_state == "CAUTION" else "Kondisi risiko normal"

    return [
        {"role": "CIO", "name": "Chief Investment Officer", "status": cio_state, "note": cio_msg},
        {"role": "MACRO", "name": "Macro Analyst", "status": macro_state, "note": f"Regime: {regime}"},
        {"role": "QUANT", "name": "Quant Analyst", "status": "ACTIVE" if ok_syms else "ERROR", "note": quant_msg},
        {"role": "RISK CRO", "name": "Risk Officer", "status": risk_state, "note": risk_msg},
        {"role": "EXEC", "name": "Execution Trader", "status": "READ-ONLY", "note": "Tanpa VPS — eksekusi MT5 nonaktif"},
        {"role": "PORTFOLIO", "name": "Portfolio Manager", "status": "STANDBY", "note": "MT5 balance tidak tersedia di cloud"},
        {"role": "INST FLOW", "name": "Institutional Flow", "status": "STANDBY", "note": "Memantau bias H1/D1 publik"},
        {"role": "BACKTEST", "name": "Backtest Engine", "status": "READY", "note": f"{len(ok_syms)}/3 pair M15+H1+D1 OK"},
        {"role": "F&O", "name": "Futures & Options", "status": "ACTIVE", "note": "Proxy futures: GC=F & CL=F"},
    ]


def build_mobile_state(state: dict[str, Any]) -> dict[str, Any]:
    """Emit compact payload matching office_server.py /api/mobile/state for HFH Android failover."""
    macro = state.get("macro") or {}
    regime = macro.get("regime", "NEUTRAL")
    sentiment = "BULLISH" if regime == "RISK_ON" else ("BEARISH" if regime == "RISK_OFF" else "NEUTRAL")
    permission = "SELECTIVE" if regime == "RISK_OFF" else "CLEAR TO TRADE"

    instruments: dict[str, Any] = {}
    decisions: dict[str, Any] = {}
    for s in state.get("symbols") or []:
        key = s["symbol"]
        plan = s.get("plan") or {}
        price = s.get("price")
        instruments[key] = {
            "symbol": key,
            "bid": price,
            "ask": price,
            "spread": 0,
            "signal": s.get("signal", "WAIT"),
            "score": f"{s.get('score', 0)}/{s.get('max_score', 6)}",
            "entry": plan.get("entry"),
            "sl": plan.get("sl"),
            "tp1": plan.get("tp1"),
            "tp2": plan.get("tp2"),
            "tp3": None,
            "risk_status": "CLOUD_WAIT" if s.get("signal") == "WAIT" else s.get("signal"),
            "lot_size": 0.0,
            "rr_ratio": "1:1.5" if plan else "-",
        }
        decisions[key] = {
            "risk_status": instruments[key]["risk_status"],
            "lot_size": 0.0,
            "rr_ratio": instruments[key]["rr_ratio"],
        }

    daily_recap = {"opened": 0, "tp": 0, "be": 0, "sl": 0, "date_wib": state.get("updated_wib", "")[:10]}
    return {
        "ok": True,
        "source": "github_cloud",
        "timestamp_utc": state.get("updated_utc"),
        "updated_wib": state.get("updated_wib"),
        "mt5_connected": False,
        "autotrade_enabled": False,
        "account": {
            "login": "CLOUD",
            "server": "GitHub Pages (VPS Offline)",
            "currency": "USD",
            "balance": 0.0,
            "equity": 0.0,
            "floating_pnl": 0.0,
            "profit": 0.0,
            "daily_pnl": 0.0,
            "margin_free": 0.0,
            "positions_count": 0,
        },
        "open_positions": [],
        "positions": [],
        "macro": {
            "sentiment": sentiment,
            "regime": regime,
            "permission": permission,
            "fng_value": 50,
            "timestamp_wib": state.get("updated_wib", ""),
            "summary": macro.get("summary", ""),
            "indicators": macro.get("indicators", []),
            "upcoming_events": [],
            "events": [],
        },
        "cio_verdict": "Cloud 24/7 Read-Only",
        "cio": {
            "verdict": "Cloud 24/7 Read-Only",
            "decisions": decisions,
            "daily_recap": daily_recap,
        },
        "journal_count": 0,
        "recap": {"opened": 0, "hit_tp": 0, "hit_be": 0, "hit_sl": 0, "days": 30},
        "daily_recap": daily_recap,
        "agents": {a["role"]: a for a in (state.get("agents") or [])},
        "instruments": instruments,
    }


def main() -> int:
    now_utc = datetime.now(timezone.utc)
    now_wib = now_utc.astimezone(WIB)

    symbols_data = [analyze_symbol(spec) for spec in SYMBOLS]
    macro_data = fetch_macro()
    agents_data = build_agents_status(symbols_data, macro_data)

    ok_count = sum(1 for s in symbols_data if s.get("status") == "OK")
    state = {
        "mode": "GITHUB_CLOUD_MONITOR",
        "execution_enabled": False,
        "updated_utc": now_utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "updated_wib": now_wib.strftime("%Y-%m-%d %H:%M WIB"),
        "timestamp": int(now_utc.timestamp()),
        "data_source": "Yahoo Finance public chart API (futures proxy for XAUUSD/USOIL)",
        "health": "OK" if ok_count == len(SYMBOLS) else ("DEGRADED" if ok_count > 0 else "ERROR"),
        "macro": macro_data,
        "agents": agents_data,
        "symbols": symbols_data,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    MOBILE_STATE_PATH.write_text(json.dumps(build_mobile_state(state), ensure_ascii=False, indent=2), encoding="utf-8")

    history = load_history()
    entry = {
        "updated_wib": state["updated_wib"],
        "timestamp": state["timestamp"],
        "regime": macro_data["regime"],
        "symbols": {
            s["symbol"]: {
                "price": s["price"],
                "signal": s["signal"],
                "score": s["score"],
                "bias": s["bias"],
            }
            for s in symbols_data
        },
    }
    history.insert(0, entry)
    history = history[:MAX_HISTORY]
    HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")

    maybe_send_telegram(state)
    print(f"[OK] Updated {STATE_PATH} ({ok_count}/{len(SYMBOLS)} symbols OK, regime={macro_data['regime']})")
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
