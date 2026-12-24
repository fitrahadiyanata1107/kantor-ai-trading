"""Chief Risk Officer (@risk-manager) validation and position sizing engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5

MAX_RISK_PCT = 0.01         # 1% max risk per trade
MIN_RR_RATIO = 2.0          # Minimum 1:2 Risk-to-Reward
MAX_DAILY_DD_PCT = 0.50     # 50% max daily drawdown -> freeze trading
MAX_DAILY_PROFIT_LIMIT = 250.0 # $250 daily profit target -> stop trading
AI_MAGIC_NUMBER = 808824  # Magic number exclusive to @exec-trader AI orders
CORRELATED_GROUPS = (
    {"XAUUSD", "XAUUSDC", "XAUUSDM", "GOLD"},
    {"BTCUSD", "BTCUSDC", "BTCUSDM"},
    {"USOIL", "USOILC", "USOILM", "WTI"},
)


def compute_daily_pnl() -> float:
    """Sum today's closed deal profit + swap + commission in MT5."""
    now_utc = datetime.now(timezone.utc)
    start_day = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    deals = mt5.history_deals_get(start_day, now_utc + timedelta(minutes=1)) or []
    realized = sum(float(d.profit) + float(d.swap) + float(d.commission) for d in deals if d.entry in (1, 2))
    acc = mt5.account_info()
    floating = float(acc.profit) if acc else 0.0
    return round(realized + floating, 2)


def compute_ai_daily_pnl() -> float:
    """Sum today's closed + floating PnL strictly from AI Agent orders (magic=808824 / HFH-CIO)."""
    now_utc = datetime.now(timezone.utc)
    start_day = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    deals = mt5.history_deals_get(start_day - timedelta(days=2), now_utc + timedelta(minutes=1)) or []
    ai_pos_ids: set[int] = {
        int(getattr(d, "position_id", 0) or 0)
        for d in deals
        if d.entry == mt5.DEAL_ENTRY_IN
        and (int(getattr(d, "magic", 0) or 0) == AI_MAGIC_NUMBER or "hfh-cio" in str(getattr(d, "comment", "") or "").lower())
        and int(getattr(d, "position_id", 0) or 0) > 0
    }
    start_ts = start_day.timestamp()
    realized = sum(
        float(d.profit) + float(d.swap) + float(d.commission)
        for d in deals
        if d.entry in (1, 2) and getattr(d, "time", 0) >= start_ts and _is_ai_deal(d, ai_pos_ids)
    )
    positions = mt5.positions_get() or []
    floating = sum(
        float(p.profit) + float(p.swap)
        for p in positions
        if int(getattr(p, "magic", 0) or 0) == AI_MAGIC_NUMBER or "hfh-cio" in str(getattr(p, "comment", "") or "").lower()
    )
    return round(realized + floating, 2)


def _is_ai_deal(deal: Any, ai_pos_ids: set[int]) -> bool:
    """Return True if an MT5 deal belongs to an order placed by the AI Agent."""
    magic = int(getattr(deal, "magic", 0) or 0)
    comment = str(getattr(deal, "comment", "") or "").lower()
    pos_id = int(getattr(deal, "position_id", 0) or 0)
    return magic == AI_MAGIC_NUMBER or "hfh-cio" in comment or (pos_id > 0 and pos_id in ai_pos_ids)


def _normalize_tracked_symbol(symbol: str) -> str | None:
    sym = symbol.upper()
    if "XAU" in sym or "GOLD" in sym:
        return "XAUUSD"
    if "BTC" in sym:
        return "BTCUSD"
    if "USOIL" in sym or "WTI" in sym:
        return "USOIL"
    return None


def compute_trade_recap(days: int = 30) -> dict[str, Any]:
    """Count AI-agent-only opened orders, TP hits, SL hits, PnL, and pair breakdown from MT5 deal history."""
    now_utc = datetime.now(timezone.utc)
    deals = mt5.history_deals_get(now_utc - timedelta(days=days), now_utc + timedelta(minutes=1)) or []

    ai_pos_ids: set[int] = {
        int(getattr(d, "position_id", 0) or 0)
        for d in deals
        if d.entry == mt5.DEAL_ENTRY_IN
        and (int(getattr(d, "magic", 0) or 0) == AI_MAGIC_NUMBER or "hfh-cio" in str(getattr(d, "comment", "") or "").lower())
        and int(getattr(d, "position_id", 0) or 0) > 0
    }

    ai_in = [d for d in deals if d.entry == mt5.DEAL_ENTRY_IN and d.type in (0, 1) and _is_ai_deal(d, ai_pos_ids)]
    ai_out = [d for d in deals if d.entry in (1, 2) and _is_ai_deal(d, ai_pos_ids)]

    opened = len(ai_in)
    hit_tp = 0
    hit_sl = 0
    hit_be = 0

    # Load tickets that had SL_PLUS from trading_journal.csv
    sl_plus_tickets = set()
    journal_path = Path(__file__).resolve().parent / "trading_journal.csv"
    if journal_path.exists():
        try:
            import csv
            with journal_path.open("r", encoding="utf-8", errors="ignore") as jf:
                reader = csv.DictReader(jf)
                for row in reader:
                    if row.get("status") == "SL_PLUS":
                        t_str = row.get("ticket", "").strip()
                        if t_str:
                            sl_plus_tickets.add(int(t_str))
        except Exception:
            pass

    for d in ai_out:
        is_tp = (d.reason == mt5.DEAL_REASON_TP or "[tp" in str(d.comment or "").lower())
        is_sl = (d.reason == mt5.DEAL_REASON_SL or "[sl" in str(d.comment or "").lower())
        # Net profit including swap and commission
        pnl = float(d.profit) + float(d.swap) + float(d.commission)
        ticket_id = int(getattr(d, "position_id", 0) or getattr(d, "order", 0) or 0)
        
        # SL+ logic: If ticket was ever SL_PLUS, hitting SL is Hit BE.
        is_sl_plus = (ticket_id in sl_plus_tickets) or (is_sl and -5.0 <= pnl <= 5.0)

        if is_tp:
            hit_tp += 1
        elif is_sl:
            if is_sl_plus or pnl >= -0.01:  # SL+ (Break Even) usually has small positive or zero profit
                hit_be += 1
            else:
                hit_sl += 1
        elif pnl < 0:
            # Manual close in loss
            hit_sl += 1


    realized_pnl = round(sum(float(d.profit) + float(d.swap) + float(d.commission) for d in ai_out), 2)

    by_symbol = {"XAUUSD": 0, "BTCUSD": 0, "USOIL": 0}
    for d in ai_in:
        norm = _normalize_tracked_symbol(str(getattr(d, "symbol", "") or ""))
        if norm:
            by_symbol[norm] += 1

    return {
        "opened": int(opened),
        "hit_tp": int(hit_tp),
        "hit_sl": int(hit_sl),
        "hit_be": int(hit_be),
        "realized_pnl": realized_pnl,
        "by_symbol": by_symbol,
        "days": days,
        "source": "AI_AGENT_ONLY",
    }


def validate_proposal(
    symbol_key: str,
    inst: dict[str, Any],
    account: dict[str, Any],
    positions: list[dict[str, Any]],
    macro_permission: str = "CLEAR TO TRADE",
) -> dict[str, Any]:
    """Validate @quant-tech setup against all 4 CRO hard rules."""
    plan = inst.get("plan") or {}
    signal = str(plan.get("signal") or "WAIT").upper()
    entry = float(plan.get("entry") or 0.0)
    sl = float(plan.get("sl") or 0.0)
    tp1 = float(plan.get("tp1") or 0.0)
    tp2 = float(plan.get("tp2") or 0.0)

    equity = float(account.get("equity") or account.get("balance") or 0.0)
    currency = str(account.get("currency") or "USD")
    daily_pnl = compute_daily_pnl()
    ai_daily_pnl = compute_ai_daily_pnl()
    daily_dd_pct = abs(min(0.0, daily_pnl)) / equity if equity > 0 else 0.0
    ai_daily_pnl_usd = (ai_daily_pnl / 100.0) if currency.upper() == "USC" else ai_daily_pnl

    risk_dist = abs(entry - sl)
    reward_dist_tp1 = abs(tp1 - entry)
    reward_dist_tp2 = abs(tp2 - entry)
    rr_tp1 = round(reward_dist_tp1 / risk_dist, 2) if risk_dist > 0 else 0.0
    rr_tp2 = round(reward_dist_tp2 / risk_dist, 2) if risk_dist > 0 else 0.0
    effective_rr = rr_tp2 if rr_tp1 < MIN_RR_RATIO and rr_tp2 >= MIN_RR_RATIO else rr_tp1

    # Hard Rule 3: Daily Drawdown >= 50%
    if daily_dd_pct >= MAX_DAILY_DD_PCT:
        return {
            "status": "REJECTED",
            "reason": f"Daily Drawdown {daily_dd_pct*100:.2f}% >= batas 50% (Akun dibekukan hari ini).",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    # Hard Rule 4: AI-only Daily Profit >= 250 USD -> Stop trading for the day
    if ai_daily_pnl_usd >= MAX_DAILY_PROFIT_LIMIT:
        return {
            "status": "REJECTED",
            "reason": f"Target Daily Profit AI ${ai_daily_pnl_usd:.2f} USD >= ${MAX_DAILY_PROFIT_LIMIT:.0f} USD/hari tercapai (Trading dihentikan hari ini).",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": ai_daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    # Macro HALT check
    if macro_permission == "HALT":
        return {
            "status": "REJECTED",
            "reason": "Protokol HALT aktif dari @macro-analyst (Berita High-Impact).",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    if signal not in ("BUY", "SELL"):
        return {
            "status": "REJECTED",
            "reason": f"Sinyal teknikal masih {signal} (belum memenuhi minimal konfirmasi).",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    # Winrate >70% Gate: Require >= 5/6 confluence and H4/H1 trend alignment
    score = int(plan.get("score") or 0)
    if score < 6:
        return {
            "status": "REJECTED",
            "reason": f"Skor konfluensi {score}/6 < 6/6 (filter ketat anti-SL aktif).",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    tfs = inst.get("timeframes") or {}
    h4_bias = str((tfs.get("H4") or {}).get("bias") or "")
    h1_bias = str((tfs.get("H1") or {}).get("bias") or "")
    if (signal == "BUY" and (h4_bias.startswith("BEARISH") or h1_bias.startswith("BEARISH"))) or (
        signal == "SELL" and (h4_bias.startswith("BULLISH") or h1_bias.startswith("BULLISH"))
    ):
        return {
            "status": "REJECTED",
            "reason": f"Konflik tren H4 ({h4_bias}) / H1 ({h1_bias}) vs {signal} (filter winrate >70%).",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    # Hard Rule 2: Minimum RR 1:2
    if effective_rr < MIN_RR_RATIO:
        return {
            "status": "REJECTED",
            "reason": f"Risk-to-Reward 1:{effective_rr} kurang dari minimum 1:2.",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    # Strategi 1: max 2 posisi terbuka per pair (HFH-CIO, order manual & scalping dikecualikan)
    live_positions = mt5.positions_get() or positions
    s1_pair_count = sum(
        1 for pos in live_positions
        if (
            "hfh-cio" in str(getattr(pos, "comment", "") if hasattr(pos, "comment") else (pos.get("comment") or "")).lower()
            or (
                int(getattr(pos, "magic", 0) if hasattr(pos, "magic") else (pos.get("magic") or 0)) == AI_MAGIC_NUMBER
                and "hfh-scalp" not in str(getattr(pos, "comment", "") if hasattr(pos, "comment") else (pos.get("comment") or "")).lower()
            )
        )
        and _normalize_tracked_symbol(str(getattr(pos, "symbol", "") if hasattr(pos, "symbol") else (pos.get("symbol") or ""))) == symbol_key.upper()
    )
    if s1_pair_count >= 2:
        return {
            "status": "REJECTED",
            "reason": f"Order Strategi 1 pada {symbol_key} mencapai batas maksimal 2 ({s1_pair_count}/2).",
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{effective_rr}",
            "daily_pnl": daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    # Hard Rule 4: Already open position on same/correlated asset
    broker_sym = str(inst.get("broker_symbol") or symbol_key).upper()
    for pos in positions:
        psym = str(pos.get("symbol") or "").upper()
        if psym == broker_sym or symbol_key.upper() in psym:
            return {
                "status": "REJECTED",
                "reason": f"Sudah ada posisi terbuka pada {psym} (batas risiko & korelasi).",
                "lot_size": 0.0,
                "risk_amount": 0.0,
                "currency": currency,
                "rr_ratio": f"1:{effective_rr}",
                "daily_pnl": daily_pnl,
                "daily_dd_pct": round(daily_dd_pct * 100, 2),
            }

    # Hard Rule 1: Fixed 1.0 lot size for Strategy 1 as requested
    risk_pct = MAX_RISK_PCT * (0.5 if macro_permission == "CAUTION" else 1.0)
    max_risk_money = equity * risk_pct

    broker_sym = str(inst.get("broker_symbol") or symbol_key).upper()
    sinfo = mt5.symbol_info(broker_sym)
    lot = 1.0
    actual_risk = 0.0
    if sinfo is not None and risk_dist > 0:
        tick_size = float(sinfo.trade_tick_size or sinfo.point or 0.01)
        tick_val = float(sinfo.trade_tick_value or 1.0)
        loss_per_lot = (risk_dist / tick_size) * tick_val if tick_size > 0 else 0.0
        if loss_per_lot > 0:
            step = float(sinfo.volume_step or 0.01)
            vmin = float(sinfo.volume_min or 0.01)
            vmax = float(sinfo.volume_max or 100.0)
            lot = max(vmin, min(vmax, round(int(1.0 / step) * step, 2)))
            actual_risk = round(lot * loss_per_lot, 2)
    else:
        actual_risk = round(1.0 * risk_dist, 2)

    return {
        "status": "APPROVED",
        "reason": "Semua 4 aturan CRO terpenuhi.",
        "lot_size": lot,
        "risk_amount": round(actual_risk, 2),
        "currency": currency,
        "rr_ratio": f"1:{effective_rr}",
        "target_tp": tp2 if rr_tp1 < MIN_RR_RATIO else tp1,
        "daily_pnl": daily_pnl,
        "daily_dd_pct": round(daily_dd_pct * 100, 2),
    }


def validate_scalp_m3_proposal(
    symbol_key: str,
    inst: dict[str, Any],
    account: dict[str, Any],
    positions: list[dict[str, Any]],
    macro_permission: str = "CLEAR TO TRADE",
) -> dict[str, Any]:
    """Validate Strategy 2 (M3 Scalping) without interfering with Strategy 1."""
    plan = inst.get("scalp_m3_plan") or {}
    signal = str(plan.get("signal") or "WAIT").upper()
    entry = float(plan.get("entry") or 0.0)
    sl = float(plan.get("sl") or 0.0)
    tp1 = float(plan.get("tp1") or 0.0)
    tp2 = float(plan.get("tp2") or 0.0)

    equity = float(account.get("equity") or account.get("balance") or 0.0)
    currency = str(account.get("currency") or "USD")
    daily_pnl = compute_daily_pnl()
    ai_daily_pnl = compute_ai_daily_pnl()
    daily_dd_pct = abs(min(0.0, daily_pnl)) / equity if equity > 0 else 0.0
    ai_daily_pnl_usd = (ai_daily_pnl / 100.0) if currency.upper() == "USC" else ai_daily_pnl

    risk_dist = abs(entry - sl)
    reward_dist_tp1 = abs(tp1 - entry)
    rr_tp1 = round(reward_dist_tp1 / risk_dist, 2) if risk_dist > 0 else 0.0

    def _reject(reason: str) -> dict[str, Any]:
        return {
            "status": "REJECTED",
            "reason": reason,
            "lot_size": 0.0,
            "risk_amount": 0.0,
            "currency": currency,
            "rr_ratio": f"1:{rr_tp1}",
            "daily_pnl": ai_daily_pnl,
            "daily_dd_pct": round(daily_dd_pct * 100, 2),
        }

    if daily_dd_pct >= MAX_DAILY_DD_PCT:
        return _reject(f"Daily Drawdown {daily_dd_pct*100:.2f}% >= 50% (Scalp M1 dibekukan).")
    if ai_daily_pnl_usd >= MAX_DAILY_PROFIT_LIMIT:
        return _reject(f"Target Daily Profit AI ${ai_daily_pnl_usd:.2f} >= $250 tercapai.")
    if macro_permission == "HALT":
        return _reject("Protokol HALT aktif dari @macro-analyst.")
    if signal not in ("BUY", "SELL"):
        return _reject(f"Sinyal Scalp M1 masih {signal}.")
    if int(plan.get("score") or 0) < 5:
        return _reject(f"Skor Scalp M1 {plan.get('score', 0)}/5 < 5/5 (filter ketat anti-SL aktif).")
    if rr_tp1 < 1.0:
        return _reject(f"RR Scalp M1 1:{rr_tp1} < 1:1.")

    # Strategi 2 (Scalping): max 4 posisi terbuka per pair (hanya hitung HFH-SCALP)
    live_positions = mt5.positions_get() or positions
    scalp_pair_count = sum(
        1 for pos in live_positions
        if "hfh-scalp" in str(getattr(pos, "comment", "") if hasattr(pos, "comment") else (pos.get("comment") or "")).lower()
        and _normalize_tracked_symbol(str(getattr(pos, "symbol", "") if hasattr(pos, "symbol") else (pos.get("symbol") or ""))) == symbol_key.upper()
    )
    if scalp_pair_count >= 4:
        return _reject(f"Order Scalping pada {symbol_key} mencapai batas maksimal 4 ({scalp_pair_count}/4).")

    broker_sym = str(inst.get("broker_symbol") or symbol_key).upper()
    sinfo = mt5.symbol_info(broker_sym)
    lot = 0.1
    actual_risk = 0.0
    if sinfo is not None and risk_dist > 0:
        tick_size = float(sinfo.trade_tick_size or sinfo.point or 0.01)
        tick_val = float(sinfo.trade_tick_value or 1.0)
        loss_per_lot = (risk_dist / tick_size) * tick_val if tick_size > 0 else 0.0
        if loss_per_lot > 0:
            step = float(sinfo.volume_step or 0.01)
            vmin = float(sinfo.volume_min or 0.01)
            vmax = float(sinfo.volume_max or 100.0)
            lot = max(vmin, min(vmax, round(int(0.1 / step) * step, 2)))
            actual_risk = round(lot * loss_per_lot, 2)
    else:
        actual_risk = round(lot * risk_dist, 2)

    return {
        "status": "APPROVED",
        "reason": "Setup Scalp M1 memenuhi aturan CRO (Trailing Stop, Tanpa TP).",
        "lot_size": lot,
        "risk_amount": round(actual_risk, 2),
        "currency": currency,
        "rr_ratio": f"1:{rr_tp1}",
        "target_tp": 0.0,
        "daily_pnl": ai_daily_pnl,
        "daily_dd_pct": round(daily_dd_pct * 100, 2),
    }
