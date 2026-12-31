"""CIO Manager (@cio-manager) coordinating @macro-analyst, @quant-tech, @risk-manager, and @exec-trader."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = BASE_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from continual_market_learner import evaluate_and_learn
from exec_trader import close_profitable_reversals, execute_approved_trade, journal_count, manage_open_positions_sl, manage_scalping_trailing_and_tiered_tp, manage_strategy1_tp1_sl_protection
from macro_data import collect_macro_state
from risk_manager import compute_daily_pnl, compute_trade_recap, validate_proposal, validate_scalp_m3_proposal

CONFIG_PATH = BASE_DIR / "office_config.json"
MACRO_ALERT_STATE_PATH = BASE_DIR / "macro_alert_state.json"
HERMES_EXE = Path(r"C:\Users\Administrator\AppData\Local\hermes\bin\hermes.exe")
WA_TARGETS = (
    "whatsapp:6281511076678@s.whatsapp.net",
    "whatsapp:628122122155@s.whatsapp.net",
    "whatsapp:6281221221125@s.whatsapp.net",
)


def _send_wa_alert(message: str) -> None:
    if not HERMES_EXE.exists():
        return
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as tf:
        tf.write(message)
        tmp_path = tf.name
    try:
        for tgt in WA_TARGETS:
            subprocess.Popen(
                [str(HERMES_EXE), "send", "--to", tgt, "--file", tmp_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass


def _check_macro_whatsapp_alerts(macro: dict[str, Any]) -> None:
    """Send 30-min pre-news schedule & post-news fundamental analysis via WhatsApp (deduped)."""
    events = macro.get("events") or macro.get("upcoming_events") or []
    if not events:
        return
    state: dict[str, bool] = {}
    if MACRO_ALERT_STATE_PATH.exists():
        try:
            state = json.loads(MACRO_ALERT_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    now_ts = datetime.now(timezone.utc).timestamp()
    changed = False
    for ev in events:
        ev_id = str(ev.get("id") or ev.get("title") or "")
        ev_ts = float(ev.get("timestamp") or 0.0)
        if not ev_id or ev_ts <= 0:
            continue
        mins = (ev_ts - now_ts) / 60.0
        if 0 < mins <= 30.0 and not state.get(f"pre_{ev_id}"):
            state[f"pre_{ev_id}"] = True
            changed = True
            _send_wa_alert(
                f"⏰ *PERINGATAN FUNDAMENTAL (30 MENIT LAGI)*\n"
                f"📰 *Berita:* {ev.get('title', ev_id)} ({ev.get('currency', 'USD')})\n"
                f"🌐 *Sentimen @macro-analyst:* {macro.get('sentiment', '-')} ({macro.get('regime', '-')})\n"
                f"🛡️ *Status:* Bersiap HALT menjelang rilis."
            )
        elif -15.0 <= mins <= 0 and not state.get(f"post_{ev_id}"):
            state[f"post_{ev_id}"] = True
            changed = True
            actual = ev.get("actual") or "-"
            forecast = ev.get("forecast") or "-"
            previous = ev.get("previous") or "-"
            ccy = ev.get("currency") or "USD"
            sent = macro.get("sentiment", "Netral")
            dot = "🟢" if "Bullish" in sent else "🔴"
            comp = "lebih tinggi" if "Bullish" in sent else "lebih rendah"
            bias_dir = "Buy" if "Bullish" in sent else "Sell"
            _send_wa_alert(
                f"⚡ *NEWS FLASH RESULT* ⚡\n"
                f"📰 *{ev.get('title', ev_id)}*\n\n"
                f"• *Actual:* {actual} {dot}\n"
                f"• *Forecast:* {forecast}\n"
                f"• *Previous:* {previous}\n\n"
                f"💡 *KESIMPULAN FUNDAMENTAL:*\n"
                f"Data dirilis *{comp}* dari ekspektasi. Ini memberi sentimen *{sent}* jangka pendek bagi *{ccy}* karena memengaruhi ekspektasi suku bunga & arus likuiditas.\n\n"
                f"👀 *WATCHLIST:*\n"
                f"Fokus cari peluang *{bias_dir}* pada pair *XAUUSD / BTCUSD / USOIL* setelah konfirmasi struktur harga di TF M15/H1."
            )
    if changed:
        MACRO_ALERT_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def load_office_config() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"autotrade_enabled": False}


def save_office_config(cfg: dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def set_autotrade(enabled: bool) -> dict[str, Any]:
    cfg = load_office_config()
    cfg["autotrade_enabled"] = bool(enabled)
    cfg["updated_at"] = datetime.now(timezone.utc).isoformat()
    save_office_config(cfg)
    return cfg


def run_cio_cycle(
    snapshot: dict[str, Any],
    macro_cache: dict[str, Any] | None = None,
    allow_execute: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run the 5-agent workflow and return (cio_report, agent_states_for_3d)."""
    cfg = load_office_config()
    autotrade_enabled = bool(cfg.get("autotrade_enabled", False))
    macro = macro_cache or collect_macro_state()
    _check_macro_whatsapp_alerts(macro)

    account = snapshot.get("account") or {}
    positions = snapshot.get("positions") or []
    instruments = snapshot.get("instruments") or {}
    daily_pnl = compute_daily_pnl() if snapshot.get("mt5_connected") else 0.0
    recap = compute_trade_recap(1) if snapshot.get("mt5_connected") else {"opened": 0, "hit_tp": 0, "hit_be": 0, "hit_sl": 0, "days": 1}

    # Pick strongest technical setup among XAUUSD, BTCUSD, USOIL
    ranked = sorted(
        instruments.items(),
        key=lambda kv: (
            1 if kv[1]["plan"]["signal"] in ("BUY", "SELL") else 0,
            kv[1]["plan"]["score"],
        ),
        reverse=True,
    )

    decisions: dict[str, Any] = {}
    top_approved: tuple[str, dict[str, Any], dict[str, Any]] | None = None

    for sym_key, inst in ranked:
        risk_res = validate_proposal(sym_key, inst, account, positions, macro["permission"])
        cio_ok = macro["permission"] != "HALT" and risk_res["status"] == "APPROVED"
        decisions[sym_key] = {
            "signal": inst["plan"]["signal"],
            "score": f"{inst['plan']['score']}/{inst['plan']['max_score']}",
            "entry": inst["plan"]["entry"],
            "sl": inst["plan"]["sl"],
            "tp1": inst["plan"]["tp1"],
            "tp2": inst["plan"]["tp2"],
            "tp3": inst["plan"]["tp3"],
            "risk_status": risk_res["status"],
            "risk_reason": risk_res["reason"],
            "lot_size": risk_res["lot_size"],
            "risk_amount": risk_res["risk_amount"],
            "rr_ratio": risk_res["rr_ratio"],
            "cio_approved": cio_ok,
        }
        if cio_ok and top_approved is None:
            top_approved = (sym_key, inst, risk_res)

    exec_result: dict[str, Any] = {
        "executed": False,
        "status": "STANDBY" if not autotrade_enabled else "WAITING_SIGNAL",
        "reason": "Autotrade NONAKTIF" if not autotrade_enabled else "Menunggu setup APPROVED dari CIO & CRO.",
    }

    if top_approved is not None and allow_execute and autotrade_enabled:
        sym_key, inst, risk_res = top_approved
        plan_s1 = inst.get("plan") or {}
        risk_tp1 = dict(risk_res, target_tp=float(plan_s1.get("tp1") or risk_res.get("target_tp") or 0.0))
        risk_tp2 = dict(risk_res, target_tp=float(plan_s1.get("tp2") or risk_res.get("target_tp") or 0.0))
        exec_result = execute_approved_trade(
            sym_key, inst, risk_tp1, cio_approved=True, autotrade_enabled=autotrade_enabled, comment_prefix="HFH-CIO-TP1"
        )
        execute_approved_trade(
            sym_key, inst, risk_tp2, cio_approved=True, autotrade_enabled=autotrade_enabled, comment_prefix="HFH-CIO-TP2"
        )

    # Strategy 2: M3 Scalping (short-duration, parallel & non-intrusive to Strategy 1)
    scalp_decisions: dict[str, Any] = {}
    top_scalp_approved: tuple[str, dict[str, Any], dict[str, Any]] | None = None
    for sym_key, inst in ranked:
        s_plan = inst.get("scalp_m3_plan") or {}
        s_risk = validate_scalp_m3_proposal(sym_key, inst, account, positions, macro["permission"])
        s_ok = macro["permission"] != "HALT" and s_risk["status"] == "APPROVED"
        scalp_decisions[sym_key] = {
            "signal": s_plan.get("signal", "WAIT"),
            "score": f"{s_plan.get('score', 0)}/{s_plan.get('max_score', 5)}",
            "entry": s_plan.get("entry"),
            "sl": s_plan.get("sl"),
            "tp1": s_plan.get("tp1"),
            "tp2": s_plan.get("tp2"),
            "risk_status": s_risk["status"],
            "risk_reason": s_risk["reason"],
            "lot_size": s_risk["lot_size"],
            "rr_ratio": s_risk["rr_ratio"],
            "cio_approved": s_ok,
        }
        if s_ok and top_scalp_approved is None:
            top_scalp_approved = (sym_key, inst, s_risk)

    scalp_exec_result: dict[str, Any] = {
        "executed": False,
        "status": "STANDBY" if not autotrade_enabled else "WAITING_SIGNAL",
        "reason": "Autotrade NONAKTIF" if not autotrade_enabled else "Menunggu setup Scalp M1 APPROVED.",
    }
    if top_scalp_approved is not None and allow_execute and autotrade_enabled:
        s_sym, s_inst, s_risk = top_scalp_approved
        # Rule 2: Re-analyze fresh M1 market data & re-validate CRO right before opening a new Scalp M1 order
        try:
            from mt5_analyzer import MT5OfficeAnalyzer
            _re_az = MT5OfficeAnalyzer()
            _fresh_snap = _re_az.collect_snapshot(target_keys=[s_sym], include_candles=False)
            _fresh_inst = (_fresh_snap.get("instruments") or {}).get(s_sym)
            if _fresh_inst:
                _fresh_risk = validate_scalp_m3_proposal(
                    s_sym, _fresh_inst, _fresh_snap.get("account") or account, _fresh_snap.get("positions") or positions, macro["permission"]
                )
                if _fresh_risk.get("status") == "APPROVED":
                    s_inst, s_risk = _fresh_inst, _fresh_risk
                else:
                    scalp_exec_result = {"executed": False, "status": "RECHECK_REJECTED", "reason": _fresh_risk.get("reason", "Analisa ulang batal.")}
                    s_inst = None
        except Exception:
            pass
        if s_inst is not None:
            scalp_exec_result = execute_approved_trade(
                s_sym,
                s_inst,
                s_risk,
                cio_approved=True,
                autotrade_enabled=autotrade_enabled,
                plan_key="scalp_m3_plan",
                comment_prefix="HFH-SCALP-M1",
            )

    sl_mgr = (
        manage_open_positions_sl(trigger_pips=50.0, lock_pips=5.0)
        if snapshot.get("mt5_connected")
        else {"liquidity_sl": [], "sl_plus": [], "user_locked": 0}
    )
    rev_closes = close_profitable_reversals(instruments) if (snapshot.get("mt5_connected") and allow_execute and autotrade_enabled) else []
    scalp_mgr = (
        manage_scalping_trailing_and_tiered_tp(
            trail_step_pips=10.0,
            instruments=snapshot.get("instruments") or {},
            allow_reverse=True,
            sar_cooldown_sec=120.0,
        )
        if (snapshot.get("mt5_connected") and allow_execute and autotrade_enabled)
        else {"trailed": [], "tiered_closed": [], "reversed": []}
    )
    s1_tp_mgr = manage_strategy1_tp1_sl_protection(instruments) if (snapshot.get("mt5_connected") and allow_execute and autotrade_enabled) else []
    cl_stats = evaluate_and_learn(instruments)
    sl_plus_moves = sl_mgr["sl_plus"]
    liq_sl_moves = sl_mgr["liquidity_sl"]

    # Top focus for bubbles
    focus_sym, focus_inst = ranked[0] if ranked else ("XAUUSD", {})
    focus_dec = decisions.get(focus_sym, {})
    focus_plan = focus_inst.get("plan", {}) if focus_inst else {}

    if macro["permission"] == "HALT":
        cio_verdict = f"WAIT & SEE — HALT ({macro.get('halt_reason', 'High-Impact News')})"
        cio_state = "HALT"
    elif top_approved is not None:
        sym_k = top_approved[0]
        d = decisions[sym_k]
        cio_verdict = f"APPROVED {sym_k} {d['signal']} {d['lot_size']} lot (RR {d['rr_ratio']})"
        cio_state = "APPROVED"
    else:
        cio_verdict = f"WAIT & SEE — Fokus {focus_sym} ({focus_dec.get('score', '0/6')}) • {focus_dec.get('risk_status', 'REJECTED')}"
        cio_state = "WAIT"

    j_count = journal_count()
    agent_states = {
        "CIO": {
            "role": "CIO Manager",
            "handle": "@cio-manager",
            "status": cio_state,
            "bubble": cio_verdict,
        },
        "MACRO": {
            "role": "Macro & Sentiment",
            "handle": "@macro-analyst",
            "status": macro["permission"],
            "bubble": f"{macro['sentiment']} ({macro['regime']}) • F&G {macro['fng_value']} • {macro['permission']}",
        },
        "QUANT": {
            "role": "Quant & Technical",
            "handle": "@quant-tech",
            "status": focus_plan.get("signal", "WAIT"),
            "bubble": (
                f"{focus_sym}: {focus_plan.get('signal', 'WAIT')} ({focus_plan.get('score', 0)}/6) "
                f"Entry {focus_plan.get('entry', '-')} | SL {focus_plan.get('sl', '-')} | TP2 {focus_plan.get('tp2', '-')}"
            ),
        },
        "RISK": {
            "role": "Risk & Portfolio CRO",
            "handle": "@risk-manager",
            "status": focus_dec.get("risk_status", "REJECTED"),
            "bubble": (
                f"{focus_dec.get('risk_status', 'REJECTED')}: "
                + (
                    f"Lot {focus_dec.get('lot_size')} | Risk {focus_dec.get('risk_amount')} {account.get('currency', '')} | RR {focus_dec.get('rr_ratio')}"
                    if focus_dec.get("risk_status") == "APPROVED"
                    else str(focus_dec.get("risk_reason", ""))[:85]
                )
            ),
        },
        "EXEC": {
            "role": "Execution & Journal",
            "handle": "@exec-trader",
            "status": "SL+ MOVED" if sl_plus_moves else ("LIQ SL" if liq_sl_moves else ("AUTO ON" if autotrade_enabled else "AUTO OFF")),
            "bubble": (
                f"SL+ aktif {len(sl_plus_moves)} order (+50p) | Pos: {len(positions)}"
                if sl_plus_moves
                else (
                    f"Pasang SL Liquidity pada {len(liq_sl_moves)} order manual | Pos: {len(positions)}"
                    if liq_sl_moves
                    else f"Auto {'ON' if autotrade_enabled else 'OFF'} • SL+ >=50p • Lock User: {sl_mgr['user_locked']} • Jurnal: {j_count}"
                )
            ),
        },
    }

    cio_report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "autotrade_enabled": autotrade_enabled,
        "daily_pnl": daily_pnl,
        "recap": recap,
        "macro": macro,
        "decisions": decisions,
        "execution": exec_result,
        "scalp_m3_decisions": scalp_decisions,
        "scalp_m3_execution": scalp_exec_result,
        "sl_plus_moves": sl_plus_moves,
        "liquidity_sl_moves": liq_sl_moves,
        "user_locked_sl": sl_mgr["user_locked"],
        "verdict": cio_verdict,
        "journal_count": j_count,
    }
    return cio_report, agent_states
