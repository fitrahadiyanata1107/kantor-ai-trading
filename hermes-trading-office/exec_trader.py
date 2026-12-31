"""Execution & Journal Trader (@exec-trader) for MetaTrader 5 + trading_journal.csv."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5

BASE_DIR = Path(__file__).resolve().parent
JOURNAL_PATH = BASE_DIR / "trading_journal.csv"
SL_STATE_PATH = BASE_DIR / "sl_state.json"
MAGIC_NUMBER = 808824
_LAST_ERROR_TS: dict[str, float] = {}

JOURNAL_FIELDS = [
    "timestamp_utc",
    "ticket",
    "symbol",
    "direction",
    "lot",
    "requested_price",
    "executed_price",
    "slippage_pts",
    "sl",
    "tp",
    "status",
    "reason",
]


def _append_journal(row: dict[str, Any]) -> None:
    write_header = not JOURNAL_PATH.exists()
    with JOURNAL_PATH.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=JOURNAL_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in JOURNAL_FIELDS})


def journal_count() -> int:
    if not JOURNAL_PATH.exists():
        return 0
    with JOURNAL_PATH.open("r", encoding="utf-8", errors="ignore") as fh:
        return max(0, sum(1 for _ in fh) - 1)


def _pip_size(symbol: str, sinfo: Any) -> float:
    """Return 1 pip in price units for XAUUSD, BTCUSD, USOIL, or FX symbols."""
    sym = symbol.upper()
    digits = int(getattr(sinfo, "digits", 2) or 2)
    point = float(getattr(sinfo, "point", 0.01) or 0.01)
    if "XAU" in sym or "GOLD" in sym:
        return 0.1
    if "BTC" in sym:
        return 1.0
    if "OIL" in sym or "WTI" in sym:
        return 0.01
    return (10.0 * point) if digits in (3, 5) else point


def _load_sl_state() -> dict[str, dict[str, Any]]:
    if SL_STATE_PATH.exists():
        try:
            return json.loads(SL_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_sl_state(state: dict[str, dict[str, Any]]) -> None:
    SL_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _compute_liquidity_sl(symbol: str, is_buy: bool, cur_price: float, price_open: float, sinfo: Any) -> float:
    """Find structural liquidity SL (below M15/H1 swing low for BUY, above swing high for SELL)."""
    digits = int(getattr(sinfo, "digits", 2) or 2)
    point = float(getattr(sinfo, "point", 0.01) or 0.01)
    pip = _pip_size(symbol, sinfo)
    stops_dist = float(getattr(sinfo, "trade_stops_level", 0) or 0) * point

    rates_m15 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M15, 0, 40)
    rates_h1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 0, 24)

    atr = 5.0 * pip
    if rates_m15 is not None and len(rates_m15) >= 15:
        ranges = [float(r["high"]) - float(r["low"]) for r in rates_m15[-14:]]
        atr = max(sum(ranges) / len(ranges), pip)

    buffer = 30.0 * pip
    anchor_ref = min(cur_price, price_open) if is_buy else max(cur_price, price_open)

    candidates: list[float] = []
    for rates in (rates_m15, rates_h1):
        if rates is None or len(rates) < 5:
            continue
        if is_buy:
            swing_low = min(float(r["low"]) for r in rates)
            if swing_low < anchor_ref:
                candidates.append(swing_low - buffer)
        else:
            swing_high = max(float(r["high"]) for r in rates)
            if swing_high > anchor_ref:
                candidates.append(swing_high + buffer)

    if is_buy:
        liq_sl = max(candidates) if candidates else (cur_price - buffer)
        liq_sl = min(liq_sl, cur_price - max(stops_dist + 2.0 * pip, 5.0 * pip))
    else:
        liq_sl = min(candidates) if candidates else (cur_price + buffer)
        liq_sl = max(liq_sl, cur_price + max(stops_dist + 2.0 * pip, 5.0 * pip))

    return round(liq_sl, digits)


def manage_open_positions_sl(trigger_pips: float = 50.0, lock_pips: float = 5.0) -> dict[str, Any]:
    """Manage open MT5 positions:
    1) Auto-attach SL at liquidity area for manual orders that have SL == 0.
    2) Move SL to SL+ (+lock_pips) when profit >= trigger_pips.
    3) Respect user manual SL edits: if user changes SL manually, lock ticket and NEVER modify again.
    """
    positions = mt5.positions_get() or []
    sl_state = _load_sl_state()
    active_keys = {str(pos.ticket) for pos in positions}
    sl_state = {k: v for k, v in sl_state.items() if k in active_keys}

    if not positions:
        _save_sl_state(sl_state)
        return {"liquidity_sl": [], "sl_plus": [], "user_locked": 0}

    term = mt5.terminal_info()
    trade_allowed = term is None or bool(term.trade_allowed)

    liq_moves: list[dict[str, Any]] = []
    sl_plus_moves: list[dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for pos in positions:
        tkey = str(pos.ticket)
        sinfo = mt5.symbol_info(pos.symbol)
        tick = mt5.symbol_info_tick(pos.symbol)
        if sinfo is None or tick is None:
            continue

        digits = int(sinfo.digits)
        point = float(sinfo.point or 0.01)
        pip = _pip_size(pos.symbol, sinfo)
        stops_dist = float(getattr(sinfo, "trade_stops_level", 0) or 0) * point
        price_open = float(pos.price_open)
        cur_sl = float(pos.sl or 0.0)
        is_buy = pos.type == 0
        is_manual = int(getattr(pos, "magic", 0) or 0) != MAGIC_NUMBER

        rec = sl_state.get(tkey)
        if rec is None:
            # First time seeing this ticket: if manual order already has SL, lock it for user;
            # if manual order has SL == 0, keep unlocked so we attach liquidity SL.
            rec = {
                "last_ai_sl": cur_sl if cur_sl > 0 else None,
                "user_locked": bool(is_manual and cur_sl > 0),
                "source": "init",
            }
            sl_state[tkey] = rec
        elif not rec.get("user_locked"):
            last_ai = rec.get("last_ai_sl")
            if last_ai is not None and abs(cur_sl - float(last_ai)) > (2.0 * point):
                # User manually modified or removed the SL -> permanently lock this ticket
                rec["user_locked"] = True
                rec["source"] = "user_manual_override"
                _append_journal({
                    "timestamp_utc": now_iso, "ticket": pos.ticket, "symbol": pos.symbol,
                    "direction": "BUY" if is_buy else "SELL", "lot": pos.volume,
                    "requested_price": price_open, "executed_price": cur_sl, "slippage_pts": 0.0,
                    "sl": cur_sl, "tp": float(pos.tp or 0.0),
                    "status": "USER_SL_LOCKED", "reason": f"User ubah SL manual ke {cur_sl} -> AI stop modifikasi",
                })

        if rec.get("user_locked") or not trade_allowed:
            continue

        cur_price = float(tick.bid if is_buy else tick.ask)

        # 1) Manual order with no SL -> attach SL at liquidity area
        if is_manual and cur_sl == 0.0:
            liq_sl = _compute_liquidity_sl(pos.symbol, is_buy, cur_price, price_open, sinfo)
            res = mt5.order_send({
                "action": mt5.TRADE_ACTION_SLTP,
                "position": int(pos.ticket),
                "symbol": pos.symbol,
                "sl": liq_sl,
                "tp": float(pos.tp or 0.0),
            })
            ok = res is not None and res.retcode == mt5.TRADE_RETCODE_DONE
            status_str = "LIQ_SL" if ok else f"LIQ_ERR_{res.retcode if res else 'NONE'}"
            if ok:
                rec["last_ai_sl"] = liq_sl
                rec["source"] = "liquidity"
                cur_sl = liq_sl
            _append_journal({
                "timestamp_utc": now_iso, "ticket": pos.ticket, "symbol": pos.symbol,
                "direction": "BUY" if is_buy else "SELL", "lot": pos.volume,
                "requested_price": price_open, "executed_price": cur_price, "slippage_pts": 0.0,
                "sl": liq_sl, "tp": float(pos.tp or 0.0),
                "status": status_str, "reason": f"Manual order tanpa SL -> pasang SL area liquidity {liq_sl}",
            })
            liq_moves.append({"ticket": pos.ticket, "symbol": pos.symbol, "new_sl": liq_sl, "ok": ok, "status": status_str})

        # 2) Manage SL for Scalp M1: Trailing Stop
        is_scalp = "SCALP-M" in str(getattr(pos, "comment", "") or "").upper()
        if is_scalp:
            # Trailing logic: Trigger at 20 pips, Trail every 10 pips
            profit_pips = ((cur_price - price_open) / pip) if is_buy else ((price_open - cur_price) / pip)
            
            # Partial Close Logic:
            scalp_positions = [p for p in positions if "SCALP-M" in str(getattr(p, "comment", "") or "").upper() and p.symbol == pos.symbol]
            if len(scalp_positions) == 3:
                # 100 pips -> close 1st, 200 pips -> close 2nd
                if profit_pips >= 200.0 and "CLOSED_200" not in str(getattr(pos, "comment", "")):
                    _close_position_volume(pos, pos.volume)
                    _append_journal({"timestamp_utc": now_iso, "ticket": pos.ticket, "symbol": pos.symbol, "status": "SCALP_PARTIAL_CLOSE", "reason": "Profit 200 pips closed"})
                elif profit_pips >= 100.0 and "CLOSED_100" not in str(getattr(pos, "comment", "")):
                    _close_position_volume(pos, pos.volume)
                    _append_journal({"timestamp_utc": now_iso, "ticket": pos.ticket, "symbol": pos.symbol, "status": "SCALP_PARTIAL_CLOSE", "reason": "Profit 100 pips closed"})

            if profit_pips >= 20.0:
                # Calculate new SL based on trailing
                trail_distance = 10.0
                ideal_sl = (cur_price - trail_distance * pip) if is_buy else (cur_price + trail_distance * pip)
                prev_sl = float(pos.sl or 0.0)
                new_sl = round(max(prev_sl, ideal_sl), digits) if is_buy else round(min(prev_sl if prev_sl > 0 else 999999.0, ideal_sl), digits)
                needs_move = (prev_sl == 0.0 or (is_buy and new_sl > prev_sl + point) or (not is_buy and (prev_sl == 0 or new_sl < prev_sl - point)))
                valid_stop = (new_sl < cur_price - stops_dist) if is_buy else (new_sl > cur_price + stops_dist)
                
                if needs_move and valid_stop:
                    res = mt5.order_send({
                        "action": mt5.TRADE_ACTION_SLTP,
                        "position": int(pos.ticket),
                        "symbol": pos.symbol,
                        "sl": new_sl,
                        "tp": 0.0,
                    })
                    ok = res is not None and res.retcode == mt5.TRADE_RETCODE_DONE
                    if ok:
                        rec["last_ai_sl"] = new_sl
                        rec["source"] = "trailing_sl"
                    _append_journal({"timestamp_utc": now_iso, "ticket": pos.ticket, "symbol": pos.symbol, "status": "TRAILING_SL" if ok else "TRAIL_ERR", "reason": f"Trailing M1 profit {profit_pips:.1f} pips, SL -> {new_sl}"})
                    sl_plus_moves.append({"ticket": pos.ticket, "symbol": pos.symbol, "profit_pips": round(profit_pips, 1), "new_sl": new_sl, "ok": ok, "status": "TRAILING_SL"})
            continue # Skip normal SL+ logic for scalps

        # Original Logic for non-scalp or fallback
        eff_trigger = 30.0 if is_scalp else trigger_pips
        eff_lock = 5.0 if is_scalp else lock_pips
        profit_pips = ((cur_price - price_open) / pip) if is_buy else ((price_open - cur_price) / pip)
        if profit_pips >= eff_trigger:
            new_sl = round(price_open + eff_lock * pip, digits) if is_buy else round(price_open - eff_lock * pip, digits)
            needs_move = (cur_sl == 0.0 or cur_sl < new_sl - point) if is_buy else (cur_sl == 0.0 or cur_sl > new_sl + point)
            valid_stop = (new_sl < cur_price - stops_dist) if is_buy else (new_sl > cur_price + stops_dist)
            if needs_move and valid_stop:
                res = mt5.order_send({
                    "action": mt5.TRADE_ACTION_SLTP,
                    "position": int(pos.ticket),
                    "symbol": pos.symbol,
                    "sl": new_sl,
                    "tp": float(pos.tp or 0.0),
                })
                ok = res is not None and res.retcode == mt5.TRADE_RETCODE_DONE
                status_str = "SL_PLUS" if ok else f"SL_ERR_{res.retcode if res else 'NONE'}"
                if ok:
                    rec["last_ai_sl"] = new_sl
                    rec["source"] = "sl_plus"
                _append_journal({
                    "timestamp_utc": now_iso, "ticket": pos.ticket, "symbol": pos.symbol,
                    "direction": "BUY" if is_buy else "SELL", "lot": pos.volume,
                    "requested_price": price_open, "executed_price": cur_price, "slippage_pts": 0.0,
                    "sl": new_sl, "tp": float(pos.tp or 0.0),
                    "status": status_str, "reason": f"Running +{profit_pips:.1f} pips (>= {trigger_pips:.0f}), SL -> {new_sl}",
                })
                sl_plus_moves.append({"ticket": pos.ticket, "symbol": pos.symbol, "profit_pips": round(profit_pips, 1), "new_sl": new_sl, "ok": ok, "status": status_str})

    _save_sl_state(sl_state)
    locked_cnt = sum(1 for v in sl_state.values() if v.get("user_locked"))
    return {"liquidity_sl": liq_moves, "sl_plus": sl_plus_moves, "user_locked": locked_cnt}


def manage_sl_plus(trigger_pips: float = 50.0, lock_pips: float = 5.0) -> list[dict[str, Any]]:
    """Backward-compatible wrapper returning SL+ moves."""
    return manage_open_positions_sl(trigger_pips=trigger_pips, lock_pips=lock_pips)["sl_plus"]


def execute_approved_trade(
    symbol_key: str,
    inst: dict[str, Any],
    risk_report: dict[str, Any],
    cio_approved: bool,
    autotrade_enabled: bool,
    plan_key: str = "plan",
    comment_prefix: str = "HFH-CIO",
) -> dict[str, Any]:
    """Execute MT5 market order ONLY when CIO + CRO approve AND autotrade is ON."""
    now_iso = datetime.now(timezone.utc).isoformat()
    broker_sym = str(inst.get("broker_symbol") or symbol_key)
    plan = inst.get(plan_key) or {}
    direction = str(plan.get("signal") or "WAIT").upper()
    lot = float(risk_report.get("lot_size") or 0.0)
    sl = float(plan.get("sl") or 0.0)
    tp = float(risk_report.get("target_tp") or plan.get("tp2") or plan.get("tp1") or 0.0)
    if "SCALP" in comment_prefix.upper() or "SCALP" in plan_key.upper():
        tp = float(risk_report.get("target_tp") or plan.get("tp1") or 0.0)

    if not autotrade_enabled:
        return {"executed": False, "status": "STANDBY", "reason": "Autotrade NONAKTIF (switch di aplikasi HFH)."}

    if not cio_approved or risk_report.get("status") != "APPROVED":
        return {"executed": False, "status": "BLOCKED", "reason": "Belum ada status APPROVED dari CIO & CRO."}

    if direction not in ("BUY", "SELL") or lot <= 0:
        return {"executed": False, "status": "INVALID_PARAMS", "reason": f"Parameter tidak valid: dir={direction}, lot={lot}"}

    term = mt5.terminal_info()
    if term is not None and not term.trade_allowed:
        msg = "Tombol Algo Trading di terminal MT5 PC dalam keadaan nonaktif."
        _append_journal({
            "timestamp_utc": now_iso, "ticket": 0, "symbol": broker_sym, "direction": direction,
            "lot": lot, "requested_price": plan.get("entry"), "executed_price": 0, "slippage_pts": 0,
            "sl": sl, "tp": tp, "status": "ERROR", "reason": msg,
        })
        return {"executed": False, "status": "MT5_ALGO_DISABLED", "reason": msg}

    acc = mt5.account_info()
    if acc is not None and not getattr(acc, "trade_allowed", True):
        msg = f"Trading pada akun {acc.login} ({acc.server}) sedang dinonaktifkan."
        return {"executed": False, "status": "ACCOUNT_TRADE_DISABLED", "reason": msg}

    sinfo = mt5.symbol_info(broker_sym)
    tick = mt5.symbol_info_tick(broker_sym)
    if sinfo is None or tick is None:
        msg = f"Simbol {broker_sym} tidak tersedia di MT5."
        return {"executed": False, "status": "ERROR", "reason": msg}

    order_type = mt5.ORDER_TYPE_BUY if direction == "BUY" else mt5.ORDER_TYPE_SELL
    req_price = float(tick.ask if direction == "BUY" else tick.bid)
    digits = int(sinfo.digits)
    point = float(sinfo.point or 0.01)

    filling = mt5.ORDER_FILLING_IOC
    if sinfo.filling_mode & 1:
        filling = mt5.ORDER_FILLING_FOK
    elif sinfo.filling_mode & 2:
        filling = mt5.ORDER_FILLING_IOC

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": broker_sym,
        "volume": lot,
        "type": order_type,
        "price": round(req_price, digits),
        "sl": round(sl, digits),
        "tp": round(tp, digits),
        "deviation": 30,
        "magic": MAGIC_NUMBER,
        "comment": f"{comment_prefix}-{symbol_key}",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": filling,
    }

    result = mt5.order_send(request)
    if result is None:
        err = str(mt5.last_error())
        _append_journal({
            "timestamp_utc": now_iso, "ticket": 0, "symbol": broker_sym, "direction": direction,
            "lot": lot, "requested_price": req_price, "executed_price": 0, "slippage_pts": 0,
            "sl": sl, "tp": tp, "status": "FAILED", "reason": err,
        })
        return {"executed": False, "status": "FAILED", "reason": err}

    if result is not None and result.retcode == mt5.TRADE_RETCODE_DONE:
        ticket_id = result.order or result.deal or 0
        if ticket_id:
            st = _load_sl_state()
            st[str(ticket_id)] = {"last_ai_sl": round(sl, digits), "user_locked": False, "source": "auto_exec"}
            _save_sl_state(st)

    exec_price = float(result.price or req_price)
    slippage_pts = round(abs(exec_price - req_price) / point, 1) if point > 0 else 0.0
    ok = result.retcode == mt5.TRADE_RETCODE_DONE
    status_str = "FILLED" if ok else f"RET_{result.retcode}"
    reason_str = f"RR {risk_report.get('rr_ratio')} | {result.comment}"

    _append_journal({
        "timestamp_utc": now_iso,
        "ticket": result.order or result.deal or 0,
        "symbol": broker_sym,
        "direction": direction,
        "lot": lot,
        "requested_price": req_price,
        "executed_price": exec_price,
        "slippage_pts": slippage_pts,
        "sl": sl,
        "tp": tp,
        "status": status_str,
        "reason": reason_str,
    })

    return {
        "executed": ok,
        "status": status_str,
        "ticket": result.order or result.deal or 0,
        "symbol": broker_sym,
        "direction": direction,
        "lot": lot,
        "price": exec_price,
        "sl": sl,
        "tp": tp,
        "slippage_pts": slippage_pts,
        "reason": reason_str,
    }


def _filling_mode(sinfo: Any) -> int:
    if getattr(sinfo, "filling_mode", 0) & 1:
        return mt5.ORDER_FILLING_FOK
    return mt5.ORDER_FILLING_IOC


def _resolve_broker_symbol(symbol_key: str) -> str:
    key = symbol_key.strip().upper()
    for cand in (key, f"{key}c", f"{key}m", f"{key}.a"):
        info = mt5.symbol_info(cand)
        if info is not None:
            mt5.symbol_select(cand, True)
            return cand
    all_syms = mt5.symbols_get() or []
    for s in all_syms:
        if key in s.name.upper():
            mt5.symbol_select(s.name, True)
            return s.name
    return key


def _matches_pair(pos_symbol: str, symbol_key: str | None) -> bool:
    if not symbol_key:
        return True
    ps = pos_symbol.upper()
    sk = symbol_key.strip().upper()
    if sk in ps:
        return True
    if sk == "XAUUSD" and "GOLD" in ps:
        return True
    if sk == "USOIL" and "WTI" in ps:
        return True
    return False


def _close_position_volume(pos: Any, volume_to_close: float) -> tuple[bool, str]:
    sym = pos.symbol
    sinfo = mt5.symbol_info(sym)
    tick = mt5.symbol_info_tick(sym)
    if sinfo is None or tick is None:
        return False, f"Simbol {sym} tidak siap."
    is_buy = pos.type == mt5.POSITION_TYPE_BUY
    close_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
    price = float(tick.bid if is_buy else tick.ask)
    digits = int(sinfo.digits)
    req = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": sym,
        "volume": float(volume_to_close),
        "type": close_type,
        "position": pos.ticket,
        "price": round(price, digits),
        "deviation": 30,
        "magic": int(getattr(pos, "magic", 0) or 0),
        "comment": "HFH-APP-CLOSE",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": _filling_mode(sinfo),
    }
    res = mt5.order_send(req)
    if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
        return True, f"#{pos.ticket} ({volume_to_close} lot) closed"
    err = res.comment if res else str(mt5.last_error())
    code = res.retcode if res else -1
    return False, f"#{pos.ticket} gagal (ret={code}: {err})"


def instant_market_order(symbol_key: str, direction: str, lot: float) -> dict[str, Any]:
    """Execute instant BUY/SELL from Android HUD with automatic liquidity SL."""
    if not mt5.initialize():
        return {"ok": False, "message": f"MT5 init gagal: {mt5.last_error()}"}
    tinfo = mt5.terminal_info()
    if not tinfo or not tinfo.trade_allowed:
        return {"ok": False, "message": "Algo Trading di MT5 sedang OFF."}

    dir_u = direction.strip().upper()
    if dir_u not in ("BUY", "SELL"):
        return {"ok": False, "message": f"Arah tidak valid: {direction}"}

    broker_sym = _resolve_broker_symbol(symbol_key)
    sinfo = mt5.symbol_info(broker_sym)
    tick = mt5.symbol_info_tick(broker_sym)
    if sinfo is None or tick is None:
        return {"ok": False, "message": f"Simbol {broker_sym} tidak ditemukan di MT5."}

    vol_min = float(getattr(sinfo, "volume_min", 0.01) or 0.01)
    vol_max = float(getattr(sinfo, "volume_max", 100.0) or 100.0)
    vol_step = float(getattr(sinfo, "volume_step", 0.01) or 0.01)
    steps = max(1, round(float(lot) / vol_step))
    norm_lot = round(min(vol_max, max(vol_min, steps * vol_step)), 2)

    is_buy = dir_u == "BUY"
    price = float(tick.ask if is_buy else tick.bid)
    digits = int(sinfo.digits)
    liq_sl = _compute_liquidity_sl(broker_sym, is_buy, price, price, sinfo)

    req = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": broker_sym,
        "volume": norm_lot,
        "type": mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL,
        "price": round(price, digits),
        "sl": round(liq_sl, digits),
        "tp": 0.0,
        "deviation": 30,
        "magic": 0,
        "comment": f"HFH-APP-{symbol_key.upper()}",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": _filling_mode(sinfo),
    }
    res = mt5.order_send(req)
    if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
        ticket = res.order or res.deal or 0
        return {
            "ok": True,
            "ticket": ticket,
            "message": f"{dir_u} {broker_sym} {norm_lot} lot @ {round(float(res.price or price), digits)} (SL {liq_sl})",
        }
    err = res.comment if res else str(mt5.last_error())
    code = res.retcode if res else -1
    return {"ok": False, "message": f"Order gagal (ret={code}): {err}"}


def move_sl_plus_pips(symbol_key: str | None = None, lock_pips: float = 10.0) -> dict[str, Any]:
    """Move SL to SL+10 pips for open positions currently in profit (> 10 pips)."""
    if not mt5.initialize():
        return {"ok": False, "message": f"MT5 init gagal: {mt5.last_error()}"}
    positions = [p for p in (mt5.positions_get() or []) if _matches_pair(p.symbol, symbol_key)]
    if not positions:
        return {"ok": False, "message": "Tidak ada posisi terbuka."}

    moved = 0
    skipped = 0
    for pos in positions:
        sinfo = mt5.symbol_info(pos.symbol)
        tick = mt5.symbol_info_tick(pos.symbol)
        if sinfo is None or tick is None:
            skipped += 1
            continue
        digits = int(sinfo.digits)
        point = float(sinfo.point or 0.01)
        pip = _pip_size(pos.symbol, sinfo)
        stops_dist = float(getattr(sinfo, "trade_stops_level", 0) or 0) * point
        is_buy = pos.type == mt5.POSITION_TYPE_BUY
        cur_price = float(tick.bid if is_buy else tick.ask)
        target_sl = round(
            (pos.price_open + lock_pips * pip) if is_buy else (pos.price_open - lock_pips * pip),
            digits,
        )
        if is_buy:
            if cur_price - pos.price_open < (lock_pips * pip + stops_dist):
                skipped += 1
                continue
            if pos.sl and pos.sl >= target_sl:
                skipped += 1
                continue
        else:
            if pos.price_open - cur_price < (lock_pips * pip + stops_dist):
                skipped += 1
                continue
            if pos.sl and pos.sl <= target_sl:
                skipped += 1
                continue

        res = mt5.order_send({
            "action": mt5.TRADE_ACTION_SLTP,
            "position": pos.ticket,
            "symbol": pos.symbol,
            "sl": target_sl,
            "tp": float(pos.tp or 0.0),
        })
        if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
            moved += 1
        else:
            skipped += 1

    if moved == 0:
        return {"ok": False, "message": f"Belum ada posisi profit > {int(lock_pips)} pips (skip: {skipped})."}
    return {"ok": True, "message": f"SL+{int(lock_pips)} pips aktif pada {moved} posisi."}


def close_half_positions(symbol_key: str) -> dict[str, Any]:
    """Close half of open positions for symbol_key; if only 1 position, close half its lotsize."""
    if not mt5.initialize():
        return {"ok": False, "message": f"MT5 init gagal: {mt5.last_error()}"}
    positions = [p for p in (mt5.positions_get() or []) if _matches_pair(p.symbol, symbol_key)]
    if not positions:
        return {"ok": False, "message": f"Tidak ada posisi {symbol_key} terbuka."}

    if len(positions) == 1:
        pos = positions[0]
        sinfo = mt5.symbol_info(pos.symbol)
        vol_min = float(getattr(sinfo, "volume_min", 0.01) or 0.01)
        vol_step = float(getattr(sinfo, "volume_step", 0.01) or 0.01)
        if pos.volume <= vol_min:
            ok, msg = _close_position_volume(pos, pos.volume)
            return {"ok": ok, "message": f"Lot minimum ({pos.volume}): {msg}"}
        half_steps = max(1, int((pos.volume / 2.0) / vol_step))
        half_vol = round(min(pos.volume - vol_step, max(vol_min, half_steps * vol_step)), 2)
        if half_vol <= 0:
            half_vol = vol_min
        ok, msg = _close_position_volume(pos, half_vol)
        return {"ok": ok, "message": f"Closed Half lot {symbol_key}: {msg}"}

    to_close = positions[: len(positions) // 2]
    closed_cnt = 0
    errors = []
    for pos in to_close:
        ok, msg = _close_position_volume(pos, pos.volume)
        if ok:
            closed_cnt += 1
        else:
            errors.append(msg)
    if closed_cnt == 0:
        return {"ok": False, "message": "; ".join(errors)}
    return {"ok": True, "message": f"Closed Half {symbol_key}: {closed_cnt}/{len(positions)} posisi ditutup."}


def close_all_positions(symbol_key: str | None = None) -> dict[str, Any]:
    """Close all open positions (or filtered by symbol_key)."""
    if not mt5.initialize():
        return {"ok": False, "message": f"MT5 init gagal: {mt5.last_error()}"}
    positions = [p for p in (mt5.positions_get() or []) if _matches_pair(p.symbol, symbol_key)]
    if not positions:
        return {"ok": False, "message": "Tidak ada posisi terbuka."}
    closed_cnt = 0
    errors = []
    for pos in positions:
        ok, msg = _close_position_volume(pos, pos.volume)
        if ok:
            closed_cnt += 1
        else:
            errors.append(msg)
    if closed_cnt == 0:
        return {"ok": False, "message": "; ".join(errors)}
    return {"ok": True, "message": f"Closed All: {closed_cnt}/{len(positions)} posisi ditutup."}


def close_profitable_reversals(instruments: dict[str, Any]) -> list[dict[str, Any]]:
    """CIO & CRO executive override: close profitable AI positions early when clear reversal appears."""
    closed_events: list[dict[str, Any]] = []
    positions = mt5.positions_get() or []
    for pos in positions:
        com = str(getattr(pos, "comment", "") or "").upper()
        is_ai = int(getattr(pos, "magic", 0) or 0) == MAGIC_NUMBER or "HFH-CIO" in com or "HFH-SCALP" in com
        if not is_ai:
            continue
        net_profit = float(getattr(pos, "profit", 0.0)) + float(getattr(pos, "swap", 0.0))
        if net_profit <= 0.0:
            continue

        psym = str(pos.symbol).upper()
        sym_key = "XAUUSD" if ("XAU" in psym or "GOLD" in psym) else ("BTCUSD" if "BTC" in psym else ("USOIL" if ("OIL" in psym or "WTI" in psym) else None))
        if not sym_key or sym_key not in instruments:
            continue

        inst = instruments[sym_key]
        tfs = inst.get("timeframes") or {}
        m1 = tfs.get("M1") or {}
        m5 = tfs.get("M5") or {}
        m15 = tfs.get("M15") or {}
        is_buy = pos.type == mt5.POSITION_TYPE_BUY
        is_scalp = "HFH-SCALP" in com

        # Clear reversal indication against open position
        rev_bear = (
            m5.get("sweep") == "BEAR_SWEEP"
            and m5.get("mss") == "BEAR_MSS"
            and m15.get("bias", "").startswith("BEARISH")
        )
        rev_bull = (
            m5.get("sweep") == "BULL_SWEEP"
            and m5.get("mss") == "BULL_MSS"
            and m15.get("bias", "").startswith("BULLISH")
        )

        # Scalping TP rule: if TP 50 pips not reached, price enters liquidity area & shows rejection -> close & re-analyze
        scalp_liq_reject = is_scalp and (
            (is_buy and (m1.get("sweep") == "BEAR_SWEEP" or m5.get("sweep") == "BEAR_SWEEP"))
            or ((not is_buy) and (m1.get("sweep") == "BULL_SWEEP" or m5.get("sweep") == "BULL_SWEEP"))
        )

        if (is_buy and rev_bear) or ((not is_buy) and rev_bull) or scalp_liq_reject:
            ok, msg = _close_position_volume(pos, pos.volume)
            if ok:
                close_status = "CIO_SCALP_LIQ_CLOSE" if scalp_liq_reject else "CIO_REV_CLOSE"
                close_reason = (
                    f"Scalp TP 50p belum tercapai, masuk area liquidity & penolakan -> Close +{net_profit:.2f} & analisa ulang"
                    if scalp_liq_reject
                    else f"Amankan profit +{net_profit:.2f} saat indikasi pembalikan M5/M15"
                )
                _append_journal({
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "ticket": pos.ticket,
                    "symbol": pos.symbol,
                    "direction": "BUY" if is_buy else "SELL",
                    "lot": pos.volume,
                    "requested_price": pos.price_open,
                    "executed_price": pos.price_current,
                    "slippage_pts": 0.0,
                    "sl": float(pos.sl or 0.0),
                    "tp": float(pos.tp or 0.0),
                    "status": close_status,
                    "reason": close_reason,
                })
                closed_events.append({"ticket": pos.ticket, "symbol": pos.symbol, "profit": round(net_profit, 2), "msg": msg})
    return closed_events


def manage_scalping_trailing_and_tiered_tp(
    trail_step_pips: float = 10.0,
    instruments: dict[str, Any] | None = None,
    allow_reverse: bool = False,
    sar_cooldown_sec: float = 120.0,
) -> dict[str, Any]:
    """Manage Strategy 2 (Scalping Trailing Stop-and-Reverse / SAR):
    - Trailing stop with configurable pip step.
    - Tiered TP: at 100p close 1 pos, 150p close 1 pos, 200p close 1 pos, leaving 1 pos trailing.
    - Protected SAR flip: reverses same-lot ONLY when spread_ok, not sideways_blocked, momentum_ok,
      opposite signal confirmed, and cooldown elapsed (prevents whipsaw over-trading).
    """
    positions = mt5.positions_get() or []
    sl_state = _load_sl_state()
    sar_flips = sl_state.setdefault("sar_last_flip", {})
    scalp_by_sym: dict[str, list[Any]] = {}
    for pos in positions:
        com = str(getattr(pos, "comment", "") or "").upper()
        if "HFH-SCALP" not in com:
            continue
        psym = str(pos.symbol).upper()
        sym_key = "XAUUSD" if ("XAU" in psym or "GOLD" in psym) else ("BTCUSD" if "BTC" in psym else ("USOIL" if ("OIL" in psym or "WTI" in psym) else psym))
        scalp_by_sym.setdefault(sym_key, []).append(pos)

    trailed: list[dict[str, Any]] = []
    tiered_closed: list[dict[str, Any]] = []
    reversed_events: list[dict[str, Any]] = []
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    now_ts = now_dt.timestamp()

    for sym_key, sym_positions in scalp_by_sym.items():
        # 1) Tiered TP: close 1 at 100p (when >3 open), 1 at 150p (when >2 open), 1 at 200p (when >1 open), leave 1 trailing
        remaining = list(sym_positions)
        for threshold_pips, min_open in ((200.0, 2), (150.0, 3), (100.0, 4)):
            if len(remaining) < min_open:
                continue
            for pos in list(remaining):
                sinfo = mt5.symbol_info(pos.symbol)
                tick = mt5.symbol_info_tick(pos.symbol)
                if sinfo is None or tick is None:
                    continue
                pip = _pip_size(pos.symbol, sinfo)
                is_buy = pos.type == mt5.POSITION_TYPE_BUY
                cur_price = float(tick.bid if is_buy else tick.ask)
                pips_profit = ((cur_price - float(pos.price_open)) if is_buy else (float(pos.price_open) - cur_price)) / pip
                if pips_profit >= threshold_pips:
                    ok, msg = _close_position_volume(pos, pos.volume)
                    if ok:
                        net_profit = float(getattr(pos, "profit", 0.0)) + float(getattr(pos, "swap", 0.0))
                        _append_journal({
                            "timestamp_utc": now_iso,
                            "ticket": pos.ticket,
                            "symbol": pos.symbol,
                            "direction": "BUY" if is_buy else "SELL",
                            "lot": pos.volume,
                            "requested_price": pos.price_open,
                            "executed_price": cur_price,
                            "slippage_pts": 0.0,
                            "sl": float(pos.sl or 0.0),
                            "tp": float(pos.tp or 0.0),
                            "status": f"SCALP_TP_{int(threshold_pips)}P",
                            "reason": f"Tiered TP {int(threshold_pips)} pips tercapai (+{pips_profit:.1f}p), closed 1 posisi",
                        })
                        tiered_closed.append({"ticket": pos.ticket, "symbol": pos.symbol, "tier": int(threshold_pips), "profit": round(net_profit, 2), "msg": msg})
                        remaining.remove(pos)
                    break

        # 2) Protected Stop-and-Reverse (SAR) flip if momentum cleanly flipped & spread/sideways filters pass
        if allow_reverse and instruments and len(remaining) == 1:
            inst = instruments.get(sym_key) or {}
            plan = inst.get("scalp_m3_plan") or {}
            pos = remaining[0]
            is_buy = pos.type == mt5.POSITION_TYPE_BUY
            want_sig = str(plan.get("signal") or "NO TRADE").upper()
            opposite = (is_buy and want_sig == "SELL") or ((not is_buy) and want_sig == "BUY")
            last_flip = float(sar_flips.get(sym_key) or 0.0)
            cooldown_ok = (now_ts - last_flip) >= sar_cooldown_sec
            can_reverse = (
                opposite
                and bool(plan.get("spread_ok", False))
                and not bool(plan.get("sideways_blocked", True))
                and bool(plan.get("momentum_ok", False))
                and bool(plan.get("allow_reverse", False))
                and cooldown_ok
            )
            if can_reverse:
                ok_close, close_msg = _close_position_volume(pos, pos.volume)
                if ok_close:
                    rev_type = mt5.ORDER_TYPE_SELL if want_sig == "SELL" else mt5.ORDER_TYPE_BUY
                    tick = mt5.symbol_info_tick(pos.symbol)
                    sinfo = mt5.symbol_info(pos.symbol)
                    if tick is not None and sinfo is not None:
                        exec_price = float(tick.ask if want_sig == "BUY" else tick.bid)
                        rev_sl = float(plan.get("sl") or 0.0)
                        rev_tp = float(plan.get("tp2") or plan.get("tp1") or 0.0)
                        res = mt5.order_send({
                            "action": mt5.TRADE_ACTION_DEAL,
                            "symbol": pos.symbol,
                            "volume": float(pos.volume),
                            "type": rev_type,
                            "price": exec_price,
                            "sl": rev_sl,
                            "tp": rev_tp,
                            "deviation": 30,
                            "magic": 20260402,
                            "comment": "HFH-SCALP-SAR",
                            "type_time": mt5.ORDER_TIME_GTC,
                            "type_filling": mt5.ORDER_FILLING_IOC,
                        })
                        sar_flips[sym_key] = now_ts
                        rev_ok = res is not None and res.retcode == mt5.TRADE_RETCODE_DONE
                        _append_journal({
                            "timestamp_utc": now_iso,
                            "ticket": getattr(res, "order", 0) if res else 0,
                            "symbol": pos.symbol,
                            "direction": want_sig,
                            "lot": float(pos.volume),
                            "requested_price": exec_price,
                            "executed_price": float(getattr(res, "price", exec_price)) if res else exec_price,
                            "slippage_pts": 0.0,
                            "sl": rev_sl,
                            "tp": rev_tp,
                            "status": "SCALP_SAR_REVERSE" if rev_ok else "SCALP_SAR_FAIL",
                            "reason": f"SAR flip dari {'BUY' if is_buy else 'SELL'} -> {want_sig} (mode={plan.get('mode')})",
                        })
                        reversed_events.append({
                            "closed_ticket": pos.ticket,
                            "symbol": pos.symbol,
                            "new_side": want_sig,
                            "lot": float(pos.volume),
                            "ok": rev_ok,
                            "msg": close_msg,
                        })
                        remaining.remove(pos)

        # 3) Trailing stop (step 10 pips) for all remaining scalping positions
        for pos in remaining:
            tkey = str(pos.ticket)
            rec = sl_state.get(tkey) or {}
            if rec.get("user_locked"):
                continue
            sinfo = mt5.symbol_info(pos.symbol)
            tick = mt5.symbol_info_tick(pos.symbol)
            if sinfo is None or tick is None:
                continue
            digits = int(sinfo.digits)
            point = float(sinfo.point or 0.01)
            pip = _pip_size(pos.symbol, sinfo)
            stops_dist = float(getattr(sinfo, "trade_stops_level", 0) or 0) * point
            is_buy = pos.type == mt5.POSITION_TYPE_BUY
            cur_price = float(tick.bid if is_buy else tick.ask)
            price_open = float(pos.price_open)
            cur_sl = float(pos.sl or 0.0)
            pips_profit = ((cur_price - price_open) if is_buy else (price_open - cur_price)) / pip
            if pips_profit < trail_step_pips:
                continue

            step_dist = trail_step_pips * pip
            desired_sl = round((cur_price - step_dist) if is_buy else (cur_price + step_dist), digits)
            if is_buy:
                if cur_price - desired_sl < stops_dist:
                    continue
                if cur_sl > 0 and desired_sl - cur_sl < step_dist:
                    continue
            else:
                if desired_sl - cur_price < stops_dist:
                    continue
                if cur_sl > 0 and cur_sl - desired_sl < step_dist:
                    continue

            res = mt5.order_send({
                "action": mt5.TRADE_ACTION_SLTP,
                "position": pos.ticket,
                "symbol": pos.symbol,
                "sl": desired_sl,
                "tp": float(pos.tp or 0.0),
            })
            if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
                sl_state[tkey] = {"last_ai_sl": desired_sl, "user_locked": False, "source": "scalp_trailing_10p"}
                trailed.append({"ticket": pos.ticket, "symbol": pos.symbol, "sl": desired_sl})

    _save_sl_state(sl_state)
    return {"trailed": trailed, "tiered_closed": tiered_closed, "reversed": reversed_events}


def manage_strategy1_tp1_sl_protection(instruments: dict[str, Any]) -> list[dict[str, Any]]:
    """Manage Strategy 1 (HFH-CIO-TP2) after TP1 is hit:
    - When TP1 is hit (or HFH-CIO-TP1 closed in profit), move SL of order 2 to safe zone (entry + 5 pips).
    - When price moves >= 50 pips past TP1, move SL of order 2 to TP1 level.
    """
    positions = mt5.positions_get() or []
    sl_state = _load_sl_state()
    tp1_open_syms = {
        str(p.symbol).upper()
        for p in positions
        if "HFH-CIO-TP1" in str(getattr(p, "comment", "") or "").upper()
    }
    moved: list[dict[str, Any]] = []

    for pos in positions:
        com = str(getattr(pos, "comment", "") or "").upper()
        if "HFH-CIO-TP2" not in com:
            continue
        tkey = str(pos.ticket)
        if (sl_state.get(tkey) or {}).get("user_locked"):
            continue

        psym = str(pos.symbol).upper()
        sym_key = "XAUUSD" if ("XAU" in psym or "GOLD" in psym) else ("BTCUSD" if "BTC" in psym else ("USOIL" if ("OIL" in psym or "WTI" in psym) else None))
        if not sym_key or sym_key not in instruments:
            continue

        sinfo = mt5.symbol_info(pos.symbol)
        tick = mt5.symbol_info_tick(pos.symbol)
        if sinfo is None or tick is None:
            continue

        digits = int(sinfo.digits)
        point = float(sinfo.point or 0.01)
        pip = _pip_size(pos.symbol, sinfo)
        stops_dist = float(getattr(sinfo, "trade_stops_level", 0) or 0) * point
        is_buy = pos.type == mt5.POSITION_TYPE_BUY
        cur_price = float(tick.bid if is_buy else tick.ask)
        price_open = float(pos.price_open)
        cur_sl = float(pos.sl or 0.0)

        plan = (instruments[sym_key].get("plan") or {})
        tp1 = float(plan.get("tp1") or 0.0)
        if tp1 <= 0.0:
            continue

        tp1_hit = (psym not in tp1_open_syms) and (
            (is_buy and cur_price > price_open) or ((not is_buy) and cur_price < price_open)
        )
        past_tp1_50p = (
            (is_buy and (cur_price - tp1) >= 50.0 * pip)
            or ((not is_buy) and (tp1 - cur_price) >= 50.0 * pip)
        )

        target_sl = None
        if past_tp1_50p:
            target_sl = round(tp1, digits)
        elif tp1_hit or (is_buy and cur_price >= tp1) or ((not is_buy) and cur_price <= tp1):
            target_sl = round((price_open + 5.0 * pip) if is_buy else (price_open - 5.0 * pip), digits)

        if target_sl is None:
            continue
        if is_buy and (cur_price - target_sl < stops_dist or (cur_sl > 0 and cur_sl >= target_sl)):
            continue
        if (not is_buy) and (target_sl - cur_price < stops_dist or (cur_sl > 0 and cur_sl <= target_sl)):
            continue

        res = mt5.order_send({
            "action": mt5.TRADE_ACTION_SLTP,
            "position": pos.ticket,
            "symbol": pos.symbol,
            "sl": target_sl,
            "tp": float(pos.tp or 0.0),
        })
        if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
            sl_state[tkey] = {"last_ai_sl": target_sl, "user_locked": False, "source": "s1_tp1_protect"}
            moved.append({"ticket": pos.ticket, "symbol": pos.symbol, "sl": target_sl})

    _save_sl_state(sl_state)
    return moved
