"""FastAPI + WebSocket server for the Hermes 3D AI Trading Office & HFH Mobile Sync."""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from cio_orchestrator import load_office_config, run_cio_cycle, set_autotrade
from exec_trader import (
    close_all_positions,
    close_half_positions,
    instant_market_order,
    move_sl_plus_pips,
)
from mt5_analyzer import MT5OfficeAnalyzer, call_gemini_flash
from scripts.macro_data import collect_macro_state

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
LOG_FILE = BASE_DIR / "office.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8")],
)
logger = logging.getLogger("hermes-office-3d")


class WSManager:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        if not self.clients:
            return
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


analyzer = MT5OfficeAnalyzer()
mt5_lock = threading.Lock()
ws_manager = WSManager()

latest_state: dict[str, Any] = {}
latest_macro: dict[str, Any] | None = None
_last_macro_ts: float = 0.0
_last_ai_ts: float = 0.0
_ai_inflight = False

hermes_briefing: dict[str, Any] = {
    "source": "cio-office",
    "summary": "Menginisialisasi 5 Divisi Kantor AI Trading...",
    "desks": {},
    "risk_note": "CRO Hard Rules: Max Risk 1% | Min RR 1:2 | Max Daily DD 3%",
    "focus_symbol": "ALL",
    "updated_at": None,
}


def _collect_and_orchestrate(macro_cache: dict[str, Any] | None, allow_execute: bool = True) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    with mt5_lock:
        snap = analyzer.collect_snapshot(include_candles=True)
        cio_report, agent_states = run_cio_cycle(snap, macro_cache=macro_cache, allow_execute=allow_execute)
    return snap, cio_report, agent_states


async def _refresh_macro_if_needed(force: bool = False) -> dict[str, Any]:
    global latest_macro, _last_macro_ts
    now = asyncio.get_running_loop().time()
    if force or latest_macro is None or (now - _last_macro_ts) >= 300.0:
        latest_macro = await asyncio.to_thread(collect_macro_state)
        _last_macro_ts = now
    return latest_macro


async def _refresh_ai_if_needed(snapshot: dict[str, Any], force: bool = False, prompt: str | None = None) -> None:
    global _last_ai_ts, _ai_inflight, hermes_briefing
    now = asyncio.get_running_loop().time()
    if _ai_inflight or not snapshot.get("mt5_connected"):
        return
    if not force and (now - _last_ai_ts) < 300.0:
        return
    _ai_inflight = True
    try:
        res = await asyncio.to_thread(call_gemini_flash, snapshot, prompt)
        _last_ai_ts = asyncio.get_running_loop().time()
        if res.get("ok") and isinstance(res.get("analysis"), dict):
            a = res["analysis"]
            hermes_briefing = {
                "source": "gemini-flash-lite",
                "summary": a.get("summary") or hermes_briefing["summary"],
                "desks": a.get("desks") or hermes_briefing["desks"],
                "risk_note": a.get("risk_note") or hermes_briefing["risk_note"],
                "focus_symbol": "ALL",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        elif hermes_briefing.get("updated_at") is None:
            insts = snapshot.get("instruments", {})
            if insts:
                hermes_briefing = {
                    "source": "mt5-multitimeframe",
                    "summary": " | ".join(
                        f"{k}: {v['plan']['signal']} ({v['plan']['score']}/6) @ {v['bid']}"
                        for k, v in insts.items()
                    ),
                    "desks": {
                        k: f"{v['plan']['signal']} ({v['plan']['score']}/6) • Entry {v['plan']['entry']} SL {v['plan']['sl']} TP2 {v['plan']['tp2']}"
                        for k, v in insts.items()
                    },
                    "risk_note": "CRO Hard Rules: Max Risk 1% | Min RR 1:2 | Max Daily DD 3%",
                    "focus_symbol": "ALL",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
    finally:
        _ai_inflight = False


def _build_state(snap: dict[str, Any], cio_report: dict[str, Any], agent_states: dict[str, Any]) -> dict[str, Any]:
    return {
        "office_name": "HERMES // 5-AGENT 3D AI TRADING OFFICE",
        "model": "gemini-flash-lite-latest",
        "snapshot": snap,
        "cio": cio_report,
        "agents": agent_states,
        "briefing": hermes_briefing,
        "clients": len(ws_manager.clients),
    }


async def _tick_loop() -> None:
    global latest_state
    interval = float(os.getenv("OFFICE_TICK_SECONDS", "1.5"))
    first_tick = True
    while True:
        try:
            macro = await _refresh_macro_if_needed(force=first_tick)
            snap, cio_rep, ag_states = await asyncio.to_thread(_collect_and_orchestrate, macro, not first_tick)
            asyncio.create_task(_refresh_ai_if_needed(snap, force=first_tick))
            latest_state = _build_state(snap, cio_rep, ag_states)
            await ws_manager.broadcast(latest_state)
            if first_tick:
                first_tick = False
                logger.info("Hermes 5-Agent 3D AI Trading Office active (mt5_connected=%s)", snap.get("mt5_connected"))
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Office tick error: %s", exc)
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_tick_loop())
    logger.info("Hermes 5-Agent 3D AI Trading Office starting tick loop...")
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        with mt5_lock:
            analyzer.shutdown()


app = FastAPI(title="Hermes 5-Agent 3D AI Trading Office", lifespan=lifespan)


@app.get("/api/health")
async def api_health() -> dict[str, Any]:
    snap = latest_state.get("snapshot", {})
    cio = latest_state.get("cio", {})
    return {
        "status": "ok",
        "mt5_connected": bool(snap.get("mt5_connected")),
        "symbols": list(snap.get("instruments", {}).keys()),
        "autotrade_enabled": bool(cio.get("autotrade_enabled", False)),
        "agents": list((latest_state.get("agents") or {}).keys()),
        "clients": len(ws_manager.clients),
    }


@app.get("/api/state")
async def api_state() -> dict[str, Any]:
    if not latest_state:
        macro = await _refresh_macro_if_needed(force=False)
        snap, cio_rep, ag_states = await asyncio.to_thread(_collect_and_orchestrate, macro, False)
        return _build_state(snap, cio_rep, ag_states)
    return latest_state


@app.get("/api/mobile/state")
async def api_mobile_state() -> dict[str, Any]:
    """Compact 24/7 sync payload for HFH Android app."""
    if not latest_state:
        await api_state()
    snap = latest_state.get("snapshot", {})
    cio = latest_state.get("cio", {})
    agents = latest_state.get("agents", {})
    acc = snap.get("account") or {}
    positions = snap.get("positions") or []

    compact_insts = {}
    for k, inst in (snap.get("instruments") or {}).items():
        dec = (cio.get("decisions") or {}).get(k, {})
        compact_insts[k] = {
            "symbol": inst.get("broker_symbol", k),
            "bid": inst.get("bid"),
            "ask": inst.get("ask"),
            "spread": inst.get("spread_points"),
            "signal": inst.get("plan", {}).get("signal"),
            "score": f"{inst.get('plan', {}).get('score', 0)}/{inst.get('plan', {}).get('max_score', 6)}",
            "entry": inst.get("plan", {}).get("entry"),
            "sl": inst.get("plan", {}).get("sl"),
            "tp1": inst.get("plan", {}).get("tp1"),
            "tp2": inst.get("plan", {}).get("tp2"),
            "tp3": inst.get("plan", {}).get("tp3"),
            "risk_status": dec.get("risk_status", "WAIT"),
            "lot_size": dec.get("lot_size", 0.0),
            "rr_ratio": dec.get("rr_ratio", "-"),
        }

    recap = cio.get("recap", {"opened": 0, "hit_tp": 0, "hit_be": 0, "hit_sl": 0, "days": 30})
    daily_recap = {
        "opened": recap.get("opened", 0),
        "tp": recap.get("hit_tp", recap.get("tp", 0)),
        "be": recap.get("hit_be", recap.get("be", 0)),
        "sl": recap.get("hit_sl", recap.get("sl", 0)),
        "date_wib": recap.get("date_wib", ""),
    }

    return {
        "ok": True,
        "timestamp_utc": snap.get("timestamp_utc"),
        "mt5_connected": bool(snap.get("mt5_connected")),
        "autotrade_enabled": bool(load_office_config().get("autotrade_enabled", False)),
        "account": {
            "login": acc.get("login"),
            "server": acc.get("server"),
            "currency": acc.get("currency", ""),
            "balance": acc.get("balance", 0.0),
            "equity": acc.get("equity", 0.0),
            "floating_pnl": acc.get("profit", 0.0),
            "profit": acc.get("profit", 0.0),
            "daily_pnl": cio.get("daily_pnl", 0.0),
            "margin_free": acc.get("margin_free", 0.0),
            "positions_count": len(positions),
        },
        "open_positions": positions,
        "positions": positions,
        "macro": cio.get("macro") or {},
        "cio_verdict": cio.get("verdict", "Standby"),
        "cio": {
            "verdict": cio.get("verdict", "Standby"),
            "decisions": cio.get("decisions") or {},
            "daily_recap": daily_recap,
        },
        "journal_count": cio.get("journal_count", 0),
        "recap": recap,
        "daily_recap": daily_recap,
        "agents": agents,
        "instruments": compact_insts,
    }


@app.post("/api/autotrade")
async def api_autotrade(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    global latest_state
    enabled = bool(payload.get("enabled", False))
    cfg = set_autotrade(enabled)
    macro = await _refresh_macro_if_needed(force=False)
    snap, cio_rep, ag_states = await asyncio.to_thread(_collect_and_orchestrate, macro, enabled)
    latest_state = _build_state(snap, cio_rep, ag_states)
    await ws_manager.broadcast(latest_state)
    logger.info("HFH Autotrade toggled -> %s", enabled)
    return {"ok": True, "autotrade_enabled": cfg["autotrade_enabled"], "cio": cio_rep}


@app.post("/api/cio/run")
async def api_cio_run() -> dict[str, Any]:
    global latest_state
    macro = await _refresh_macro_if_needed(force=True)
    snap, cio_rep, ag_states = await asyncio.to_thread(_collect_and_orchestrate, macro, True)
    await _refresh_ai_if_needed(snap, force=True)
    latest_state = _build_state(snap, cio_rep, ag_states)
    await ws_manager.broadcast(latest_state)
    return latest_state


@app.post("/api/analyze")
async def api_analyze(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return await api_cio_run()


@app.post("/api/trade/action")
async def api_trade_action(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    global latest_state
    action = str(payload.get("action") or "").strip().upper()
    symbol = str(payload.get("symbol") or "XAUUSD").strip().upper()
    lot = float(payload.get("lot") or 0.01)

    if action in ("BUY", "SELL"):
        res = await asyncio.to_thread(instant_market_order, symbol, action, lot)
    elif action == "SL_PLUS_10":
        res = await asyncio.to_thread(move_sl_plus_pips, symbol, 10.0)
    elif action == "CLOSE_HALF":
        res = await asyncio.to_thread(close_half_positions, symbol)
    elif action == "CLOSE_ALL":
        res = await asyncio.to_thread(close_all_positions, None)
    else:
        return {"ok": False, "message": f"Aksi tidak dikenal: {action}"}

    macro = await _refresh_macro_if_needed(force=False)
    snap, cio_rep, ag_states = await asyncio.to_thread(_collect_and_orchestrate, macro, False)
    latest_state = _build_state(snap, cio_rep, ag_states)
    await ws_manager.broadcast(latest_state)
    logger.info("HFH Instant Trade Action %s (%s lot=%s) -> %s", action, symbol, lot, res)
    return res


@app.post("/api/hermes-update")
async def api_hermes_update(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    global hermes_briefing, latest_state
    desks = dict(hermes_briefing.get("desks", {}))
    for k, v in (payload.get("desks") or {}).items():
        if v:
            desks[str(k).upper()] = str(v)
    hermes_briefing = {
        "source": str(payload.get("source") or "hermes-agent"),
        "summary": str(payload.get("summary") or hermes_briefing["summary"]),
        "desks": desks,
        "risk_note": str(payload.get("risk_note") or hermes_briefing.get("risk_note", "")),
        "focus_symbol": str(payload.get("focus_symbol") or "ALL").upper(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if latest_state:
        latest_state["briefing"] = hermes_briefing
        await ws_manager.broadcast(latest_state)
    return {"ok": True, "briefing": hermes_briefing}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws_manager.connect(ws)
    try:
        if latest_state:
            await ws.send_json(latest_state)
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
    except Exception:
        ws_manager.disconnect(ws)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=os.getenv("OFFICE_HOST", "0.0.0.0"),
        port=int(os.getenv("OFFICE_PORT", "8088")),
        reload=False,
        log_config=None,
    )
