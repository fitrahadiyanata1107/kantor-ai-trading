"""FastAPI server & WebSocket broadcaster for Kantor AI Agent XAUUSD."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .agents import MultiAgentOffice
from .market_data import MarketDataProvider, NewsCalendarProvider

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"

load_dotenv(ROOT_DIR / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("kantor-ai")


class ConnectionManager:
    """Manages active WebSocket clients."""

    def __init__(self) -> None:
        self.active: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.active.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        if not self.active:
            return
        dead: list[WebSocket] = []
        for ws in list(self.active):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active.discard(ws)


market_provider = MarketDataProvider()
news_provider = NewsCalendarProvider()
office = MultiAgentOffice(market_provider, news_provider)
ws_manager = ConnectionManager()
latest_state: dict[str, Any] = {}


async def _agent_loop() -> None:
    global latest_state
    interval = float(os.getenv("UPDATE_INTERVAL_SECONDS", "1.2"))
    while True:
        try:
            latest_state = await office.evaluate_tick()
            await ws_manager.broadcast(latest_state)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Error in agent loop: %s", exc)
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global latest_state
    latest_state = await office.evaluate_tick()
    task = asyncio.create_task(_agent_loop())
    logger.info(
        "FHFX 3-Room Kantor AI berjalan [%s | TF M5 & M15] (simulation_mode=%s, mt5_connected=%s, gemini_enabled=%s)",
        ", ".join(market_provider.resolved_symbols.values()),
        market_provider.simulation_mode,
        market_provider.mt5_connected,
        office.gemini_enabled,
    )
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        market_provider.shutdown()


app = FastAPI(title="Kantor AI Agent - XAUUSD", lifespan=lifespan)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "simulation_mode": market_provider.simulation_mode,
        "mt5_connected": market_provider.mt5_connected,
        "gemini_enabled": office.gemini_enabled,
        "clients": len(ws_manager.active),
    }


@app.get("/api/state")
async def get_state() -> dict[str, Any]:
    if not latest_state:
        return await office.evaluate_tick()
    return latest_state


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws_manager.connect(ws)
    try:
        if latest_state:
            await ws.send_json(latest_state)
        while True:
            # Keep connection open; ignore any client ping/text frames
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
    except Exception:
        ws_manager.disconnect(ws)


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)
