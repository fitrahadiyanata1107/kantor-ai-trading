"""MetaTrader 5 market analyzer & Gemini Flash integration for Hermes AI Trading Office."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5
import numpy as np

DEFAULT_MT5_PATH = r"C:\Program Files\MetaTrader 5\terminal64.exe"
HERMES_ENV_PATH = Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / ".env"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent"
OFFICE_UPDATE_URL = "http://127.0.0.1:8088/api/hermes-update"


@dataclass(frozen=True)
class SymbolSpec:
    key: str
    title: str
    candidates: tuple[str, ...]
    color: str


SYMBOLS: tuple[SymbolSpec, ...] = (
    SymbolSpec("XAUUSD", "XAUUSD • GOLD", ("XAUUSDc", "XAUUSD", "XAUUSDm", "GOLD"), "#fbbf24"),
    SymbolSpec("BTCUSD", "BTCUSD • BITCOIN", ("BTCUSDc", "BTCUSD", "BTCUSDm"), "#38bdf8"),
    SymbolSpec("USOIL", "USOIL • CRUDE OIL", ("USOILc", "USOIL", "USOILm", "WTI"), "#a78bfa"),
)


def load_all_api_keys() -> list[dict[str, str]]:
    """Resolve all configured API keys and classify them by provider type."""
    keys_info: list[dict[str, str]] = []
    seen: set[str] = set()
    target_env_vars = ("GOOGLE_API_KEY", "GEMINI_API_KEY", "FREEMODEL_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY")

    def add_key(k: str) -> None:
        k = k.strip().strip('"').strip("'")
        if not k or k in seen: return
        seen.add(k)
        if k.startswith("gsk_"): keys_info.append({"provider": "groq", "key": k})
        elif k.startswith("AIza"): keys_info.append({"provider": "gemini", "key": k})
        else: keys_info.append({"provider": "gemini", "key": k})

    for name in target_env_vars:
        val = os.environ.get(name, "").strip()
        if val:
            for part in val.split(","): add_key(part)
    if HERMES_ENV_PATH.exists():
        try:
            for line in HERMES_ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line: continue
                k, v = line.split("=", 1)
                k_norm = k.strip().upper()
                if k_norm in target_env_vars or "KEY" in k_norm:
                    val = v.strip().strip('"').strip("'")
                    for part in val.split(","): add_key(part)
        except Exception: pass
    return keys_info


def _ema(values: np.ndarray, period: int) -> np.ndarray:
    if len(values) == 0:
        return values
    alpha = 2.0 / (period + 1.0)
    out = np.empty_like(values, dtype=float)
    out[0] = float(values[0])
    for i in range(1, len(values)):
        out[i] = alpha * float(values[i]) + (1.0 - alpha) * out[i - 1]
    return out


def _rsi(closes: np.ndarray, period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains[-period:]))
    avg_loss = float(np.mean(losses[-period:]))
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def _atr(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14) -> float:
    if len(closes) < period + 1:
        return float(np.mean(highs - lows)) if len(highs) else 0.0
    prev_close = closes[:-1]
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(np.abs(highs[1:] - prev_close), np.abs(lows[1:] - prev_close)),
    )
    return float(np.mean(tr[-period:]))


def _analyze_tf(symbol: str, timeframe: int, digits: int) -> dict[str, Any]:
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, 80)
    if rates is None or len(rates) < 25:
        return {"bias": "NEUTRAL", "ema20": 0.0, "ema50": 0.0, "rsi": 50.0, "atr": 0.0, "candles": []}

    opens = np.array([r["open"] for r in rates], dtype=float)
    highs = np.array([r["high"] for r in rates], dtype=float)
    lows = np.array([r["low"] for r in rates], dtype=float)
    closes = np.array([r["close"] for r in rates], dtype=float)

    ema20 = _ema(closes, 20)
    ema50 = _ema(closes, 50)
    rsi = _rsi(closes, 14)
    atr = _atr(highs, lows, closes, 14)

    last_close = float(closes[-1])
    e20 = float(ema20[-1])
    e50 = float(ema50[-1])

    if last_close > e20 > e50:
        bias = "BULLISH"
    elif last_close < e20 < e50:
        bias = "BEARISH"
    elif e20 > e50:
        bias = "BULLISH_WEAK"
    elif e20 < e50:
        bias = "BEARISH_WEAK"
    else:
        bias = "NEUTRAL"

    # Detect recent liquidity sweep & FVG over last 15 closed bars
    prev_high = float(np.max(highs[-18:-3]))
    prev_low = float(np.min(lows[-18:-3]))
    recent_high = float(np.max(highs[-3:]))
    recent_low = float(np.min(lows[-3:]))
    sweep = "NONE"
    if recent_high > prev_high and last_close < prev_high:
        sweep = "BEAR_SWEEP"
    elif recent_low < prev_low and last_close > prev_low:
        sweep = "BULL_SWEEP"

    fvg = "NONE"
    for idx in range(len(rates) - 6, len(rates) - 1):
        if lows[idx] > highs[idx - 2]:
            fvg = "BULL_FVG"
        elif highs[idx] < lows[idx - 2]:
            fvg = "BEAR_FVG"

    # ICT: Market Structure Shift (MSS) & Premium/Discount Dealing Range
    swing_high_30 = float(np.max(highs[-30:]))
    swing_low_30 = float(np.min(lows[-30:]))
    eq_level = (swing_high_30 + swing_low_30) / 2.0
    ict_zone = "DISCOUNT" if last_close <= eq_level else "PREMIUM"
    mss = "NONE"
    if last_close > prev_high:
        mss = "BULL_MSS"
    elif last_close < prev_low:
        mss = "BEAR_MSS"

    # SnD: Supply & Demand Zone detection (origin candle before strong impulse > 1.0*ATR)
    snd_zone = "NONE"
    tol = max(0.6 * atr, 1e-6)
    for idx in range(len(rates) - 20, len(rates) - 2):
        impulse = closes[idx + 1] - opens[idx + 1]
        if impulse > 1.0 * atr and closes[idx] < opens[idx]:
            z_low, z_high = float(lows[idx]), float(opens[idx])
            if z_low - tol <= last_close <= z_high + tol:
                snd_zone = "AT_DEMAND"
        elif impulse < -1.0 * atr and closes[idx] > opens[idx]:
            z_low, z_high = float(opens[idx]), float(highs[idx])
            if z_low - tol <= last_close <= z_high + tol:
                snd_zone = "AT_SUPPLY"

    # Price Action: Pin Bar / Rejection Wick & Engulfing on last closed bar [-2] or [-1]
    pa_signal = "NONE"
    for idx in (-2, -1):
        o, h, l, c = float(opens[idx]), float(highs[idx]), float(lows[idx]), float(closes[idx])
        body = abs(c - o)
        upper_wick = h - max(o, c)
        lower_wick = min(o, c) - l
        if lower_wick >= max(2.0 * body, 0.4 * atr) and upper_wick <= max(body, 0.25 * atr):
            pa_signal = "BULL_PIN"
        elif upper_wick >= max(2.0 * body, 0.4 * atr) and lower_wick <= max(body, 0.25 * atr):
            pa_signal = "BEAR_PIN"
    if pa_signal == "NONE" and len(rates) >= 3:
        po, pc = float(opens[-3]), float(closes[-3])
        co, cc = float(opens[-2]), float(closes[-2])
        if pc < po and cc > co and cc >= po and co <= pc:
            pa_signal = "BULL_ENGULF"
        elif pc > po and cc < co and cc <= po and co >= pc:
            pa_signal = "BEAR_ENGULF"

    candles = [
        {
            "t": int(r["time"]),
            "o": round(float(r["open"]), digits),
            "h": round(float(r["high"]), digits),
            "l": round(float(r["low"]), digits),
            "c": round(float(r["close"]), digits),
        }
        for r in rates[-24:]
    ]

    return {
        "bias": bias,
        "close": round(last_close, digits),
        "ema20": round(e20, digits),
        "ema50": round(e50, digits),
        "rsi": rsi,
        "atr": round(atr, digits),
        "swing_high": round(swing_high_30, digits),
        "swing_low": round(swing_low_30, digits),
        "sweep": sweep,
        "fvg": fvg,
        "mss": mss,
        "ict_zone": ict_zone,
        "snd_zone": snd_zone,
        "pa_signal": pa_signal,
        "candles": candles,
    }


def _score_setup(tfs: dict[str, dict[str, Any]], price: float, digits: int) -> dict[str, Any]:
    d1, h4, h1, m15, m5 = tfs["D1"], tfs["H4"], tfs["H1"], tfs["M15"], tfs["M5"]
    bull_pts = 0
    bear_pts = 0
    checks: list[dict[str, Any]] = []

    for label, tf_data in (
        ("D1 Macro", d1),
        ("H4 Structure", h4),
        ("H1 Trend", h1),
        ("M15 Setup", m15),
    ):
        is_bull = tf_data["bias"].startswith("BULLISH")
        is_bear = tf_data["bias"].startswith("BEARISH")
        if is_bull:
            bull_pts += 1
        if is_bear:
            bear_pts += 1
        checks.append({
            "label": label,
            "ok": is_bull or is_bear,
            "dir": "BULL" if is_bull else ("BEAR" if is_bear else "NEUTRAL"),
            "val": tf_data["bias"],
        })

    # M5 trigger + ICT Liquidity Sweep / MSS check
    m5_bull = (
        m5["bias"].startswith("BULLISH")
        or m5.get("sweep") == "BULL_SWEEP"
        or m15.get("sweep") == "BULL_SWEEP"
        or m5.get("mss") == "BULL_MSS"
        or m15.get("mss") == "BULL_MSS"
    )
    m5_bear = (
        m5["bias"].startswith("BEARISH")
        or m5.get("sweep") == "BEAR_SWEEP"
        or m15.get("sweep") == "BEAR_SWEEP"
        or m5.get("mss") == "BEAR_MSS"
        or m15.get("mss") == "BEAR_MSS"
    )
    if m5_bull:
        bull_pts += 1
    if m5_bear:
        bear_pts += 1
    sweep_val = (
        m5["sweep"] if m5.get("sweep", "NONE") != "NONE"
        else (m15["sweep"] if m15.get("sweep", "NONE") != "NONE"
              else (m5["mss"] if m5.get("mss", "NONE") != "NONE" else m5["bias"]))
    )
    checks.append({
        "label": "ICT Sweep/MSS",
        "ok": m5_bull or m5_bear,
        "dir": "BULL" if (m5_bull and not m5_bear) else ("BEAR" if (m5_bear and not m5_bull) else "NEUTRAL"),
        "val": sweep_val,
    })

    # ICT (FVG/Discount-Premium) + SnD (Demand/Supply) + Price Action (Pin/Engulf) + RSI
    has_bull_ict = any(tf.get("fvg") == "BULL_FVG" for tf in (m15, h1, m5)) or m15.get("ict_zone") == "DISCOUNT"
    has_bear_ict = any(tf.get("fvg") == "BEAR_FVG" for tf in (m15, h1, m5)) or m15.get("ict_zone") == "PREMIUM"
    has_demand = any(tf.get("snd_zone") == "AT_DEMAND" for tf in (m15, h1, m5))
    has_supply = any(tf.get("snd_zone") == "AT_SUPPLY" for tf in (m15, h1, m5))
    has_bull_pa = any(tf.get("pa_signal") in ("BULL_PIN", "BULL_ENGULF") for tf in (m15, h1, m5))
    has_bear_pa = any(tf.get("pa_signal") in ("BEAR_PIN", "BEAR_ENGULF") for tf in (m15, h1, m5))

    fvg_bull = (has_bull_ict or has_demand or has_bull_pa) and m15["rsi"] <= 68
    fvg_bear = (has_bear_ict or has_supply or has_bear_pa) and m15["rsi"] >= 32
    if fvg_bull:
        bull_pts += 1
    if fvg_bear:
        bear_pts += 1
    fvg_val = next((tf.get("fvg") for tf in (m15, h1, m5) if tf.get("fvg", "NONE") != "NONE"), "NONE")
    snd_val = next((tf.get("snd_zone") for tf in (m15, h1, m5) if tf.get("snd_zone", "NONE") != "NONE"), m15.get("ict_zone", "NONE"))
    pa_val = next((tf.get("pa_signal") for tf in (m15, h1, m5) if tf.get("pa_signal", "NONE") != "NONE"), "NONE")
    dominant_dir = "BULL" if bull_pts >= bear_pts else "BEAR"
    checks.append({
        "label": "ICT+SnD+PA",
        "ok": fvg_bull or fvg_bear,
        "dir": dominant_dir if (fvg_bull and fvg_bear) else ("BULL" if fvg_bull else ("BEAR" if fvg_bear else "NEUTRAL")),
        "val": f"{fvg_val}/{snd_val}/{pa_val} (RSI {m15['rsi']})",
    })

    overall_bias = "BULL" if bull_pts > bear_pts else ("BEAR" if bear_pts > bull_pts else "NEUTRAL")
    for c in checks:
        c["ok"] = c["dir"] == dominant_dir

    atr = max(m15["atr"], h1["atr"] * 0.5, m5["atr"] * 1.5, 1e-6)
    h4_bull = h4["bias"].startswith("BULLISH")
    h1_bull = h1["bias"].startswith("BULLISH")
    h4_bear = h4["bias"].startswith("BEARISH")
    h1_bear = h1["bias"].startswith("BEARISH")
    rsi_ok_buy = m15["rsi"] <= 68 and h1["rsi"] <= 70
    rsi_ok_sell = m15["rsi"] >= 32 and h1["rsi"] >= 30

    if bull_pts > bear_pts and bull_pts >= 5 and h4_bull and h1_bull and rsi_ok_buy:
        direction = "BUY"
        score = bull_pts
        sl = round(price - 1.2 * atr, digits)
        tp1 = round(price + 1.5 * atr, digits)
        tp2 = round(price + 2.5 * atr, digits)
        tp3 = round(price + 4.0 * atr, digits)
    elif bear_pts > bull_pts and bear_pts >= 5 and h4_bear and h1_bear and rsi_ok_sell:
        direction = "SELL"
        score = bear_pts
        sl = round(price + 1.2 * atr, digits)
        tp1 = round(price - 1.5 * atr, digits)
        tp2 = round(price - 2.5 * atr, digits)
        tp3 = round(price - 4.0 * atr, digits)
    else:
        direction = "WAIT"
        score = max(bull_pts, bear_pts)
        sl = round(price - 1.2 * atr, digits) if bull_pts >= bear_pts else round(price + 1.2 * atr, digits)
        tp1 = round(price + 1.5 * atr, digits) if bull_pts >= bear_pts else round(price - 1.5 * atr, digits)
        tp2 = round(price + 2.5 * atr, digits) if bull_pts >= bear_pts else round(price - 2.5 * atr, digits)
        tp3 = round(price + 4.0 * atr, digits) if bull_pts >= bear_pts else round(price - 4.0 * atr, digits)

    return {
        "bias": overall_bias,
        "signal": direction,
        "score": score,
        "max_score": 6,
        "entry": round(price, digits),
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "checks": checks,
    }


def _score_scalp_m3(
    tfs: dict[str, dict[str, Any]],
    price: float,
    digits: int,
    symbol_key: str = "XAUUSD",
    spread_pts: int = 0,
) -> dict[str, Any]:
    """Strategy 2: Momentum Trailing Stop-and-Reverse (SAR) Scalping with spread & sideways protection."""
    h1, m15, m5, m1 = tfs["H1"], tfs["M15"], tfs["M5"], tfs["M1"]
    bull_pts = 0
    bear_pts = 0

    # 1. KONTEKS & BIAS (M5/M15 dominant + M1 state)
    m15_bull = m15["bias"].startswith("BULLISH")
    m15_bear = m15["bias"].startswith("BEARISH")
    m5_bull = m5["bias"].startswith("BULLISH")
    m5_bear = m5["bias"].startswith("BEARISH")
    m1_bull_bias = m1["bias"].startswith("BULLISH")
    m1_bear_bias = m1["bias"].startswith("BEARISH")

    for tf_data in (h1, m15, m5, m1):
        if tf_data["bias"].startswith("BULLISH"):
            bull_pts += 1
        elif tf_data["bias"].startswith("BEARISH"):
            bear_pts += 1

    atr_m1 = max(float(m1.get("atr") or 0.0), 1e-6)
    ema20_m1 = float(m1.get("ema20") or price)
    ema50_m1 = float(m1.get("ema50") or price)
    close_m1 = float(m1.get("close") or price)
    rsi_m1 = float(m1.get("rsi") or 50.0)
    ema_gap = abs(ema20_m1 - ema50_m1)
    dist_ema20 = abs(close_m1 - ema20_m1)

    # Sideways / whipsaw protection (anti ping-pong)
    in_rsi_deadzone = 46.0 <= rsi_m1 <= 54.0
    m1_sweep = str(m1.get("sweep") or "NONE")
    m1_mss = str(m1.get("mss") or "NONE")
    sideways_blocked = (
        m1["bias"] == "NEUTRAL"
        or ema_gap < 0.15 * atr_m1
        or (in_rsi_deadzone and m1_mss == "NONE")
    )
    if sideways_blocked:
        m1_state = "SIDEWAYS/CHOPPY"
    elif dist_ema20 > 0.25 * atr_m1:
        m1_state = "MOMENTUM_TREND"
    else:
        m1_state = "PULLBACK"

    # 2. DETEKSI JEBAKAN & MOMENTUM BREAKOUT (M1)
    m1_pa_bull = m1_sweep == "BULL_SWEEP" or m1_mss == "BULL_MSS" or m1.get("pa_signal") in ("BULL_PIN", "BULL_ENGULF")
    m1_pa_bear = m1_sweep == "BEAR_SWEEP" or m1_mss == "BEAR_MSS" or m1.get("pa_signal") in ("BEAR_PIN", "BEAR_ENGULF")
    if m1_pa_bull:
        bull_pts += 1
    if m1_pa_bear:
        bear_pts += 1

    if m1_sweep != "NONE":
        trap_status = m1_sweep
    elif m1_mss != "NONE":
        trap_status = f"VALID_BREAKOUT ({m1_mss})"
    else:
        trap_status = "NO_SWEEP"

    # 3. FILTER BIAYA & SPREAD PROTECTION
    point = 10.0 ** (-digits)
    spread_price = spread_pts * point
    spread_pips = spread_pts / (10.0 if digits in (3, 5) else 1.0)
    cost_ok = True
    cost_reason = f"Spread {spread_pts} pts ({spread_pips:.1f} pips) aman"
    if symbol_key == "XAUUSD" and spread_pips > 25.0:
        cost_ok = False
        cost_reason = f"Spread XAUUSD {spread_pips:.1f} pips (> 25) terlalu lebar"
    elif symbol_key == "BTCUSD" and spread_pips > 80.0:
        cost_ok = False
        cost_reason = f"Spread BTCUSD {spread_pips:.1f} pips melebar"
    elif symbol_key == "USOIL" and spread_pips > 6.0:
        cost_ok = False
        cost_reason = f"Spread USOIL {spread_pips:.1f} pips melebar"

    # 4. FILTER MODE MOMENTUM (avoid chasing overextended spike)
    not_overextended = dist_ema20 <= 2.2 * atr_m1
    momentum_bull = (
        m1_bull_bias
        and ema20_m1 > ema50_m1
        and close_m1 > ema20_m1
        and (m5_bull or m15_bull or m1_mss == "BULL_MSS")
        and not_overextended
    )
    momentum_bear = (
        m1_bear_bias
        and ema20_m1 < ema50_m1
        and close_m1 < ema20_m1
        and (m5_bear or m15_bear or m1_mss == "BEAR_MSS")
        and not_overextended
    )
    momentum_ok = (momentum_bull or momentum_bear) and not sideways_blocked

    # 5. SKENARIO EKSEKUSI TRAILING STOP-AND-REVERSE (SAR)
    want_buy = bull_pts > bear_pts and bull_pts >= 4 and momentum_bull and rsi_m1 <= 70
    want_sell = bear_pts > bull_pts and bear_pts >= 4 and momentum_bear and rsi_m1 >= 30

    m1_swing_low = float(m1.get("swing_low") or (price - 1.5 * atr_m1))
    m1_swing_high = float(m1.get("swing_high") or (price + 1.5 * atr_m1))
    sar_dist = max(spread_price * 2.5, 0.9 * atr_m1)

    no_trade_reasons: list[str] = []
    if not cost_ok:
        no_trade_reasons.append(cost_reason)
    if sideways_blocked:
        no_trade_reasons.append("Sideways/choppy terdeteksi — SAR & entry ditahan")
    if not not_overextended:
        no_trade_reasons.append("Harga overextended dari EMA20 M1 (> 2.2 ATR)")

    if want_buy:
        sl = round(min(m1_swing_low - 0.25 * atr_m1, price - sar_dist), digits)
        sl_dist = max(price - sl, 1e-6)
        if sl_dist < spread_price * 2.0:
            no_trade_reasons.append("Jarak SAR/SL terlalu sempit vs spread")
        tp1 = round(price + sl_dist, digits)
        tp2 = round(price + 1.5 * sl_dist, digits)
        tp3 = round(price + 2.0 * sl_dist, digits)
        invalidation = f"Reverse SELL jika close M1/trailing tembus {sl}"
        direction = "NO TRADE" if no_trade_reasons else "BUY"
        score = bull_pts
    elif want_sell:
        sl = round(max(m1_swing_high + 0.25 * atr_m1, price + sar_dist), digits)
        sl_dist = max(sl - price, 1e-6)
        if sl_dist < spread_price * 2.0:
            no_trade_reasons.append("Jarak SAR/SL terlalu sempit vs spread")
        tp1 = round(price - sl_dist, digits)
        tp2 = round(price - 1.5 * sl_dist, digits)
        tp3 = round(price - 2.0 * sl_dist, digits)
        invalidation = f"Reverse BUY jika close M1/trailing tembus {sl}"
        direction = "NO TRADE" if no_trade_reasons else "SELL"
        score = bear_pts
    else:
        if (m1_bull_bias and m5_bear and m1_sweep != "BULL_SWEEP") or (m1_bear_bias and m5_bull and m1_sweep != "BEAR_SWEEP"):
            no_trade_reasons.append("M1 berlawanan arah M5 tanpa konfirmasi reversal sweep")
        elif not no_trade_reasons:
            no_trade_reasons.append("Momentum / konfluensi SAR belum memenuhi syarat")
        direction = "NO TRADE"
        score = max(bull_pts, bear_pts)
        is_b = bull_pts >= bear_pts
        sl = round(min(m1_swing_low - 0.25 * atr_m1, price - sar_dist), digits) if is_b else round(max(m1_swing_high + 0.25 * atr_m1, price + sar_dist), digits)
        sl_dist = abs(price - sl)
        tp1 = round(price + sl_dist, digits) if is_b else round(price - sl_dist, digits)
        tp2 = round(price + 1.5 * sl_dist, digits) if is_b else round(price - 1.5 * sl_dist, digits)
        tp3 = round(price + 2.0 * sl_dist, digits) if is_b else round(price - 2.0 * sl_dist, digits)
        invalidation = f"Tunggu momentum bersih sejajar M5 ({m5['bias']})"

    if not cost_ok:
        mode = "BLOCKED_SPREAD"
    elif sideways_blocked:
        mode = "STANDBY_SIDEWAYS"
    elif momentum_ok:
        mode = "MOMENTUM_SAR"
    else:
        mode = "STANDBY_MOMENTUM"

    return {
        "strategy": "SCALP_SAR_MOMENTUM",
        "mode": mode,
        "bias": "BULL" if bull_pts > bear_pts else ("BEAR" if bear_pts > bull_pts else "NEUTRAL"),
        "signal": direction,
        "score": score,
        "max_score": 5,
        "m3_state": m1_state,
        "momentum_ok": momentum_ok,
        "spread_ok": cost_ok,
        "sideways_blocked": sideways_blocked,
        "allow_reverse": bool(cost_ok and not sideways_blocked and momentum_ok and direction in ("BUY", "SELL")),
        "sar_distance": round(sar_dist, digits),
        "reverse_trigger": sl,
        "trap_status": trap_status,
        "cost_filter": cost_reason,
        "invalidation": invalidation,
        "no_trade_reason": "; ".join(no_trade_reasons) if direction == "NO TRADE" else "",
        "entry": round(price, digits),
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
    }


class MT5OfficeAnalyzer:
    """Thread-safe wrapper around MetaTrader 5 for XAUUSD, BTCUSD, USOIL."""

    def __init__(self, mt5_path: str = DEFAULT_MT5_PATH) -> None:
        self.mt5_path = mt5_path
        self.connected = False
        self.resolved: dict[str, str] = {}

    def ensure_connected(self) -> bool:
        if self.connected and mt5.terminal_info() is not None:
            return True
        ok = mt5.initialize(path=self.mt5_path)
        if not ok:
            ok = mt5.initialize()
        self.connected = bool(ok)
        if self.connected:
            for spec in SYMBOLS:
                for cand in spec.candidates:
                    info = mt5.symbol_info(cand)
                    if info is not None:
                        mt5.symbol_select(cand, True)
                        self.resolved[spec.key] = cand
                        break
        return self.connected

    def shutdown(self) -> None:
        if self.connected:
            mt5.shutdown()
            self.connected = False

    def collect_snapshot(self, target_keys: list[str] | None = None, include_candles: bool = True) -> dict[str, Any]:
        if not self.ensure_connected():
            return {"mt5_connected": False, "error": str(mt5.last_error()), "instruments": {}, "positions": []}

        keys = set(k.upper() for k in target_keys) if target_keys else {s.key for s in SYMBOLS}
        instruments: dict[str, Any] = {}

        for spec in SYMBOLS:
            if spec.key not in keys:
                continue
            broker_sym = self.resolved.get(spec.key)
            if not broker_sym:
                continue
            info = mt5.symbol_info(broker_sym)
            tick = mt5.symbol_info_tick(broker_sym)
            if info is None or tick is None:
                continue
            digits = int(info.digits)
            bid = round(float(tick.bid), digits)
            ask = round(float(tick.ask), digits)
            mid = round((bid + ask) / 2.0, digits)
            spread_pts = int(info.spread)

            tfs = {
                "M1": _analyze_tf(broker_sym, mt5.TIMEFRAME_M1, digits),
                "M3": _analyze_tf(broker_sym, mt5.TIMEFRAME_M3, digits),
                "M5": _analyze_tf(broker_sym, mt5.TIMEFRAME_M5, digits),
                "M15": _analyze_tf(broker_sym, mt5.TIMEFRAME_M15, digits),
                "H1": _analyze_tf(broker_sym, mt5.TIMEFRAME_H1, digits),
                "H4": _analyze_tf(broker_sym, mt5.TIMEFRAME_H4, digits),
                "D1": _analyze_tf(broker_sym, mt5.TIMEFRAME_D1, digits),
            }
            plan = _score_setup(tfs, mid, digits)
            scalp_m3_plan = _score_scalp_m3(tfs, mid, digits, symbol_key=spec.key, spread_pts=spread_pts)

            if not include_candles:
                for tf_data in tfs.values():
                    tf_data.pop("candles", None)

            instruments[spec.key] = {
                "key": spec.key,
                "broker_symbol": broker_sym,
                "title": spec.title,
                "color": spec.color,
                "digits": digits,
                "bid": bid,
                "ask": ask,
                "mid": mid,
                "spread_points": spread_pts,
                "timeframes": tfs,
                "plan": plan,
                "scalp_m3_plan": scalp_m3_plan,
            }

        acc = mt5.account_info()
        account = (
            {
                "login": acc.login,
                "server": acc.server,
                "currency": acc.currency,
                "balance": round(float(acc.balance), 2),
                "equity": round(float(acc.equity), 2),
                "profit": round(float(acc.profit), 2),
                "margin_free": round(float(acc.margin_free), 2),
            }
            if acc
            else {}
        )

        raw_positions = mt5.positions_get() or []
        positions = [
            {
                "ticket": p.ticket,
                "symbol": p.symbol,
                "type": "BUY" if p.type == 0 else "SELL",
                "volume": p.volume,
                "price_open": p.price_open,
                "sl": p.sl,
                "tp": p.tp,
                "profit": round(float(p.profit), 2),
            }
            for p in raw_positions
        ]

        return {
            "mt5_connected": True,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "account": account,
            "positions": positions,
            "instruments": instruments,
        }


def call_gemini_flash(snapshot: dict[str, Any], user_prompt: str | None = None) -> dict[str, Any]:
    """Generate structured Indonesian trading-office commentary via multi-provider failover."""
    api_entries = load_all_api_keys()
    if not api_entries:
        return {"ok": False, "error": "No API keys configured"}

    compact_instruments = {}
    for k, inst in snapshot.get("instruments", {}).items():
        compact_instruments[k] = {
            "broker_symbol": inst["broker_symbol"],
            "bid": inst["bid"], "ask": inst["ask"],
            "spread_points": inst["spread_points"], "plan": inst["plan"],
            **{tf: {x: inst["timeframes"][tf][x] for x in ("bias", "ema20", "ema50", "rsi", "sweep", "fvg", "swing_high", "swing_low")}
                for tf in ("D1", "H4", "H1", "M15", "M5") if tf in inst.get("timeframes", {})}
        }

    prompt = (
        "Kamu adalah Supervisor & Tim Analis Kantor AI Trading (XAUUSD, BTCUSD, USOIL) terhubung ke MetaTrader 5. "
        "Gunakan HANYA angka pada data MT5 JSON berikut. Jawab dalam bahasa Indonesia ringkas dan tegas. "
        "Kembalikan JSON valid dengan field: "
        '{"summary": "<ringkasan pasar 2 kalimat>", '
        '"desks": {"XAUUSD": "<status/komentar 1 kalimat>", "BTCUSD": "<status/komentar 1 kalimat>", "USOIL": "<status/komentar 1 kalimat>"}, '
        '"risk_note": "<catatan risiko 1 kalimat>"}. '
        f"Pertanyaan tambahan: {user_prompt or 'Analisa kondisi terkini semua instrumen.'}\n"
        f"Data MT5:\n{json.dumps({'account': snapshot.get('account'), 'positions': snapshot.get('positions'), 'instruments': compact_instruments}, ensure_ascii=False)}"
    )

    last_err = ""
    for entry in api_entries:
        provider, api_key = entry["provider"], entry["key"]
        for attempt in range(2):
            try:
                if provider == "groq":
                    url = "https://api.groq.com/openai/v1/chat/completions"
                    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
                    payload = {"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}, "temperature": 0.2, "max_tokens": 450}
                    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                    with urllib.request.urlopen(req, timeout=12) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    text = body["choices"][0]["message"]["content"]
                else:
                    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent"
                    headers = {"Content-Type": "application/json", "X-goog-api-key": api_key}
                    payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 350, "responseMimeType": "application/json"}}
                    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                    with urllib.request.urlopen(req, timeout=12) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    text = body["candidates"][0]["content"]["parts"][0]["text"]
                    return {"ok": True, "model": "gemini-flash-lite-latest", "analysis": json.loads(text)}

                return {"ok": True, "model": f"{provider}-model", "analysis": json.loads(text)}

            except urllib.error.HTTPError as exc:
                last_err = f"{provider} HTTP {exc.code}: {exc.reason}"
                if exc.code == 429: break
                if exc.code in (500, 502, 503, 504) and attempt < 1: time.sleep(1.0); continue
                break
            except Exception as exc:
                last_err = f"{provider} Error: {exc}"
                if attempt < 1: time.sleep(0.8); continue
                break
    return {"ok": False, "error": f"All API keys failed. Last error: {last_err}"}


def push_to_office(payload: dict[str, Any], url: str = OFFICE_UPDATE_URL) -> bool:
    """Notify the running 3D Trading Office server of a fresh Hermes AI analysis."""
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def format_whatsapp_report(
    snap: dict[str, Any],
    ai_res: dict[str, Any] | None = None,
    office_url: str = "http://192.168.22.189:8088/",
    cio_report: dict[str, Any] | None = None,
) -> str:
    """Format live MT5 M5-D1 + 5-Agent CIO analysis cleanly for WhatsApp delivery."""
    if not snap.get("mt5_connected"):
        return f"⚠️ MetaTrader 5 belum terhubung ({snap.get('error', 'unknown')}).\n3D Office: {office_url}"

    acc = snap.get("account") or {}
    positions = snap.get("positions") or []
    ai_analysis = (ai_res or {}).get("analysis") or {}
    ai_desks = ai_analysis.get("desks") or {}
    cio_decs = (cio_report or {}).get("decisions") or {}
    macro = (cio_report or {}).get("macro") or {}

    blocks: list[str] = []
    for key, inst in (snap.get("instruments") or {}).items():
        tfs = inst["timeframes"]
        plan = inst["plan"]
        checks_ok = ", ".join(c["label"] for c in plan["checks"] if c["ok"]) or "-"
        desk_note = ai_desks.get(key) or ""
        dec = cio_decs.get(key) or {}

        tf_lines = [
            f"• *{tf_name}:* {tfs[tf_name]['bias']} | EMA20 {tfs[tf_name]['ema20']} vs EMA50 {tfs[tf_name]['ema50']} | RSI {tfs[tf_name]['rsi']} | {tfs[tf_name]['sweep']}/{tfs[tf_name]['fvg']}"
            for tf_name in ("D1", "H4", "H1", "M15", "M5")
            if tf_name in tfs
        ]

        lines = [
            f"📊 *{inst['title']}* (`{inst['broker_symbol']}`)",
            f"• Harga: Bid *{inst['bid']}* | Ask *{inst['ask']}* (Spread {inst['spread_points']})",
            "",
            "*Analisa @quant-tech (D1 • H4 • H1 • M15 • M5):*",
            *tf_lines,
            "",
            f"• *Sinyal:* *{plan['signal']}* (Bias {plan['bias']} • Skor {plan['score']}/{plan['max_score']})",
            f"• *Konfirmasi:* {checks_ok}",
            "",
            "*Rencana Trading:*",
            f"• *Entry:* {plan['entry']}",
            f"• *SL:* {plan['sl']}",
            f"• *TP1:* {plan['tp1']}",
            f"• *TP2:* {plan['tp2']}",
            f"• *TP3:* {plan['tp3']}",
            "",
            f"⚡ *Strategi 2 (Scalp M1):* *{inst.get('scalp_m3_plan', {}).get('signal', 'NO TRADE')}* ({inst.get('scalp_m3_plan', {}).get('score', 0)}/5 • {inst.get('scalp_m3_plan', {}).get('m3_state', '-')}) | {inst.get('scalp_m3_plan', {}).get('trap_status', '-')}\n  ↳ SL Swing M1: {inst.get('scalp_m3_plan', {}).get('sl', '-')} | TP1 (1:1): {inst.get('scalp_m3_plan', {}).get('tp1', '-')} | TP2 (1:1.5): {inst.get('scalp_m3_plan', {}).get('tp2', '-')} | {inst.get('scalp_m3_plan', {}).get('cost_filter', '')}",
        ]
        if dec:
            lines.extend([
                "",
                f"🛡️ *@risk-manager (CRO):* *{dec.get('risk_status', 'WAIT')}* | Lot {dec.get('lot_size', 0)} | Risk {dec.get('risk_amount', 0)} {acc.get('currency', '')} | RR {dec.get('rr_ratio', '-')}",
                f"  ↳ {dec.get('risk_reason', '')}",
            ])
        if desk_note:
            lines.append(f"• *Catatan AI:* {desk_note}")
        blocks.append("\n".join(lines))

    pos_lines = [
        f"  - #{p['ticket']} {p['symbol']} {p['type']} {p['volume']} @ {p['price_open']} (P/L: {p['profit']})"
        for p in positions[:5]
    ]
    pos_text = "\n".join(pos_lines) if pos_lines else "Tidak ada posisi terbuka."
    auto_flag = "ON" if (cio_report or {}).get("autotrade_enabled") else "OFF"
    macro_line = f"🌐 *@macro-analyst:* {macro.get('sentiment', 'Netral')} ({macro.get('regime', 'TRANSISI')}) • {macro.get('permission', 'CLEAR TO TRADE')}"
    cio_line = f"👔 *@cio-manager:* {(cio_report or {}).get('verdict', 'WAIT & SEE')}"

    recap = (cio_report or {}).get("recap") or {}
    footer = [
        "────────────────────",
        macro_line,
        cio_line,
        f"⚡ *@exec-trader:* Autotrade *{auto_flag}* | Jurnal: {(cio_report or {}).get('journal_count', 0)}",
        f"💼 *MT5:* Bal {acc.get('balance', '--')} {acc.get('currency', '')} | Eq {acc.get('equity', '--')} | P/L {acc.get('profit', 0)} | Posisi: {len(positions)}",
        f"📈 *Rekap (30h):* Order Dibuka: {recap.get('opened', 0)} | Hit TP: {recap.get('hit_tp', 0)} | Hit SL: {recap.get('hit_sl', 0)}",
        pos_text,
        f"🖥️ *3D Kantor AI:* {office_url}",
    ]
    return "\n\n".join(blocks) + "\n\n" + "\n".join(footer)


def main() -> None:
    parser = argparse.ArgumentParser(description="Hermes MT5 Trading Office Analyzer")
    parser.add_argument("--symbols", default="XAUUSD,BTCUSD,USOIL", help="Comma-separated symbols")
    parser.add_argument("--ai", action="store_true", help="Include Gemini Flash commentary")
    parser.add_argument("--prompt", default="", help="Optional question for Gemini")
    parser.add_argument("--push", action="store_true", help="Push briefing to 3D Trading Office")
    parser.add_argument("--candles", action="store_true", help="Include M5/M15/H1 candle arrays")
    parser.add_argument("--format", choices=("json", "whatsapp"), default="json", help="Output format")
    args = parser.parse_args()

    analyzer = MT5OfficeAnalyzer()
    try:
        keys = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
        snap = analyzer.collect_snapshot(target_keys=keys, include_candles=args.candles)
        ai_res = call_gemini_flash(snap, args.prompt or None) if args.ai and snap.get("mt5_connected") else None
        out: dict[str, Any] = {"snapshot": snap}
        if ai_res is not None:
            out["gemini"] = ai_res
        if args.push and snap.get("mt5_connected"):
            desks = (ai_res or {}).get("analysis", {}).get("desks", {})
            if not desks:
                desks = {
                    k: (
                        f"{inst['plan']['signal']} ({inst['plan']['score']}/6) • "
                        f"D1:{inst['timeframes']['D1']['bias']} H4:{inst['timeframes']['H4']['bias']} "
                        f"H1:{inst['timeframes']['H1']['bias']} M15:{inst['timeframes']['M15']['bias']} M5:{inst['timeframes']['M5']['bias']} • "
                        f"Entry {inst['plan']['entry']} SL {inst['plan']['sl']} TP1 {inst['plan']['tp1']}"
                    )
                    for k, inst in snap.get("instruments", {}).items()
                }
            summary = (ai_res or {}).get("analysis", {}).get("summary")
            if not summary:
                parts = [
                    f"{k}: {inst['plan']['signal']} ({inst['plan']['score']}/6) @ {inst['bid']}"
                    for k, inst in snap.get("instruments", {}).items()
                ]
                summary = "Update MT5 MTF (M5–D1) — " + " | ".join(parts)
            push_payload = {
                "source": "hermes-agent",
                "summary": summary,
                "desks": desks,
                "risk_note": (ai_res or {}).get("analysis", {}).get("risk_note", "Gunakan SL sesuai ATR & manajemen risiko."),
                "focus_symbol": keys[0] if len(keys) == 1 else "ALL",
            }
            out["pushed_to_3d_office"] = push_to_office(push_payload)
        if args.format == "whatsapp":
            from cio_orchestrator import run_cio_cycle
            cio_rep = None
            if snap.get("mt5_connected"):
                cio_rep, _ = run_cio_cycle(snap, allow_execute=False)
            print(format_whatsapp_report(snap, ai_res, cio_report=cio_rep))
        else:
            print(json.dumps(out, ensure_ascii=False, indent=2))
    finally:
        analyzer.shutdown()


if __name__ == "__main__":
    main()
