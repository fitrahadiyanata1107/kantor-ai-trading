"""Market data (MT5 multi-symbol + simulation fallback) and economic news calendar."""

from __future__ import annotations

import logging
import os
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)

try:
    import MetaTrader5 as mt5  # type: ignore
except ImportError:
    mt5 = None  # pragma: no cover

FOREX_FACTORY_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"


@dataclass(frozen=True)
class InstrumentSpec:
    key: str
    title: str
    accent: str
    candidates: tuple[str, ...]
    sim_base: float
    pip_unit: float
    sl_buffer: float
    min_risk: float
    zone_min_width: float
    zone_offset: float
    sim_offset: int


INSTRUMENTS: tuple[InstrumentSpec, ...] = (
    InstrumentSpec(
        key="XAUUSD",
        title="XAUUSD • GOLD",
        accent="#10f5a0",
        candidates=("XAUUSDc", "XAUUSD", "XAUUSDm", "GOLD"),
        sim_base=3692.50,
        pip_unit=0.10,
        sl_buffer=2.50,
        min_risk=3.00,
        zone_min_width=4.50,
        zone_offset=6.00,
        sim_offset=0,
    ),
    InstrumentSpec(
        key="BTCUSD",
        title="BTCUSD • BITCOIN",
        accent="#fbbf24",
        candidates=("BTCUSDc", "BTCUSD", "BTCUSDm"),
        sim_base=46800.00,
        pip_unit=1.00,
        sl_buffer=85.00,
        min_risk=120.00,
        zone_min_width=180.00,
        zone_offset=240.00,
        sim_offset=14,
    ),
    InstrumentSpec(
        key="USOIL",
        title="USOIL • CRUDE OIL",
        accent="#22d3ee",
        candidates=("USOILc", "USOIL", "USOILm", "WTI"),
        sim_base=77.65,
        pip_unit=0.01,
        sl_buffer=0.25,
        min_risk=0.35,
        zone_min_width=0.45,
        zone_offset=0.65,
        sim_offset=28,
    ),
)


@dataclass
class Candle:
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: int = 100

    def to_dict(self) -> dict[str, Any]:
        return {
            "time": self.time,
            "o": round(self.open, 2),
            "h": round(self.high, 2),
            "l": round(self.low, 2),
            "c": round(self.close, 2),
        }


@dataclass
class AccountInfo:
    login: int
    server: str
    currency: str
    balance: float
    equity: float
    profit: float
    margin: float
    margin_free: float
    positions: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "login": self.login,
            "server": self.server,
            "currency": self.currency,
            "balance": round(self.balance, 2),
            "equity": round(self.equity, 2),
            "profit": round(self.profit, 2),
            "margin": round(self.margin, 2),
            "margin_free": round(self.margin_free, 2),
            "positions": self.positions,
        }


@dataclass
class MarketSnapshot:
    spec: InstrumentSpec
    symbol: str
    price: float
    bid: float
    ask: float
    spread: float
    prev_price: float
    m5_candles: list[Candle]
    m15_candles: list[Candle]
    mt5_connected: bool
    simulation_mode: bool
    sim_phase: str = "APPROACHING"
    sim_zone: tuple[float, float] = (3690.0, 3695.0)
    sim_bias: str = "BULLISH"
    sim_liquidity_swept: bool = False
    sim_mss_confirmed: bool = False


@dataclass
class NewsState:
    has_high_impact_near: bool = False
    upcoming_event: str | None = None
    minutes_to_event: int | None = None
    last_checked: float = 0.0
    source: str = "ForexFactory"
    events_today: list[dict[str, Any]] = field(default_factory=list)


class NewsCalendarProvider:
    """Fetches USD High-Impact economic events from Forex Factory JSON feed."""

    def __init__(self, cache_ttl_seconds: int = 900) -> None:
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cached_events: list[dict[str, Any]] = []
        self._last_fetch: float = 0.0

    async def check_usd_high_impact(self, window_minutes: int = 60) -> NewsState:
        now_ts = time.time()
        if now_ts - self._last_fetch > self.cache_ttl_seconds:
            await self._refresh_feed()

        now_utc = datetime.now(timezone.utc)
        nearest_event: str | None = None
        nearest_delta: int | None = None
        has_near = False
        today_list: list[dict[str, Any]] = []

        for ev in self._cached_events:
            if ev.get("country") != "USD" or ev.get("impact") != "High":
                continue
            dt = self._parse_event_dt(ev.get("date"))
            if dt is None:
                continue
            delta_min = int(round((dt - now_utc).total_seconds() / 60.0))
            if dt.date() == now_utc.date():
                today_list.append({
                    "title": ev.get("title", "USD News"),
                    "minutes": delta_min,
                })
            if -15 <= delta_min <= window_minutes:
                has_near = True
                if nearest_delta is None or abs(delta_min) < abs(nearest_delta):
                    nearest_delta = delta_min
                    nearest_event = ev.get("title", "USD High Impact")
            elif delta_min > window_minutes and (nearest_delta is None or delta_min < nearest_delta):
                if not has_near:
                    nearest_delta = delta_min
                    nearest_event = ev.get("title", "USD High Impact")

        return NewsState(
            has_high_impact_near=has_near,
            upcoming_event=nearest_event,
            minutes_to_event=nearest_delta,
            last_checked=self._last_fetch,
            events_today=today_list[:5],
        )

    async def _refresh_feed(self) -> None:
        self._last_fetch = time.time()
        try:
            timeout = aiohttp.ClientTimeout(total=6)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(FOREX_FACTORY_URL) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        if isinstance(data, list):
                            self._cached_events = data
                            return
                    logger.warning("ForexFactory feed returned status %s", resp.status)
        except Exception as exc:
            logger.debug("ForexFactory fetch fallback: %s", exc)

    @staticmethod
    def _parse_event_dt(raw: Any) -> datetime | None:
        if not isinstance(raw, str) or not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            return None


class _SimRoomState:
    def __init__(self, spec: InstrumentSpec) -> None:
        self.spec = spec
        self.tick_count = spec.sim_offset
        self.price = spec.sim_base
        self.prev_price = spec.sim_base
        self.zone_low = round(spec.sim_base - spec.zone_offset, 2)
        self.zone_high = round(self.zone_low + spec.zone_min_width, 2)
        self.bias = "BULLISH"
        self.m15: list[Candle] = []
        self.m5: list[Candle] = []
        self._seed()

    def _seed(self) -> None:
        now = int(time.time())
        step_scale = self.spec.pip_unit * 4.0
        cur = self.spec.sim_base - step_scale * 16
        for i in range(24):
            o = cur
            c = round(o + random.uniform(-step_scale * 0.4, step_scale * 1.1), 2)
            h = round(max(o, c) + random.uniform(step_scale * 0.2, step_scale * 0.7), 2)
            l = round(min(o, c) - random.uniform(step_scale * 0.2, step_scale * 0.7), 2)
            self.m15.append(Candle(now - (24 - i) * 900, o, h, l, c))
            cur = c
        self.m5 = [
            Candle(
                now - (24 - i) * 300,
                self.spec.sim_base - step_scale * 0.5,
                self.spec.sim_base + step_scale * 0.5,
                self.spec.sim_base - step_scale * 0.7,
                self.spec.sim_base,
            )
            for i in range(24)
        ]

    def step(self) -> MarketSnapshot:
        self.tick_count += 1
        cycle_len = 48
        step = (self.tick_count - 1) % cycle_len
        if step == 0 and self.tick_count > 1:
            self.zone_low = round(self.spec.sim_base - self.spec.zone_offset, 2)
            self.zone_high = round(self.zone_low + self.spec.zone_min_width, 2)

        buf = self.spec.sl_buffer * 0.5
        if step < 12:
            p = step / 11.0
            target = (self.zone_high + self.spec.zone_offset * 0.6) * (1 - p) + (self.zone_high + buf * 0.2) * p
            phase, swept, mss = "APPROACHING", False, False
        elif step < 22:
            p = (step - 12) / 9.0
            target = self.zone_high * (1 - p) + self.zone_low * p
            phase, swept, mss = "IN_ZONE", False, False
        elif step < 31:
            p = (step - 22) / 8.0
            target = (self.zone_low - buf) if p < 0.45 else (self.zone_low + buf)
            phase, swept, mss = "LIQUIDITY_SWEPT", True, False
        elif step < 42:
            p = (step - 31) / 10.0
            target = self.zone_low + buf + p * self.spec.zone_min_width * 1.4
            phase, swept, mss = "MSS_CONFIRMED", True, True
        else:
            target = self.zone_high + self.spec.zone_min_width * 0.8 + (step - 42) * self.spec.pip_unit * 2.0
            phase, swept, mss = "ENTRY_ACTIVE", True, True

        noise = random.uniform(-self.spec.pip_unit * 1.5, self.spec.pip_unit * 1.5)
        new_price = round(target + noise, 2)
        self.prev_price = self.price
        self.price = new_price

        last_m15 = self.m15[-1]
        if self.tick_count % 5 == 0:
            nc = Candle(int(time.time()), last_m15.close, max(last_m15.close, new_price), min(last_m15.close, new_price), new_price)
            self.m15 = (self.m15 + [nc])[-24:]
        else:
            last_m15.close = new_price
            last_m15.high = max(last_m15.high, new_price)
            last_m15.low = min(last_m15.low, new_price)

        last_m5 = self.m5[-1]
        last_m5.close = new_price
        last_m5.high = max(last_m5.high, new_price)
        last_m5.low = min(last_m5.low, new_price)

        spread = round(self.spec.pip_unit * 2.0, 2)
        return MarketSnapshot(
            spec=self.spec,
            symbol=self.spec.key,
            price=new_price,
            bid=round(new_price - spread / 2, 2),
            ask=round(new_price + spread / 2, 2),
            spread=spread,
            prev_price=self.prev_price,
            m5_candles=list(self.m5),
            m15_candles=list(self.m15),
            mt5_connected=False,
            simulation_mode=True,
            sim_phase=phase,
            sim_zone=(self.zone_low, self.zone_high),
            sim_bias=self.bias,
            sim_liquidity_swept=swept,
            sim_mss_confirmed=mss,
        )


class MarketDataProvider:
    """Provides M5/M15 candles, live ticks, and account info for XAUUSD, BTCUSD, and USOIL."""

    def __init__(self) -> None:
        self.requested_sim = os.getenv("SIMULATION_MODE", "true").lower() in ("1", "true", "yes")
        self.mt5_connected = False
        self.resolved_symbols: dict[str, str] = {s.key: s.key for s in INSTRUMENTS}
        self._prev_prices: dict[str, float] = {s.key: s.sim_base for s in INSTRUMENTS}
        self._sim_rooms: dict[str, _SimRoomState] = {s.key: _SimRoomState(s) for s in INSTRUMENTS}

        if not self.requested_sim:
            self.mt5_connected = self._init_mt5()
            if not self.mt5_connected:
                logger.warning("MT5 tidak terdeteksi/gagal konek; beralih otomatis ke mode simulasi.")

    @property
    def symbol(self) -> str:
        return self.resolved_symbols.get("XAUUSD", "XAUUSD")

    @property
    def simulation_mode(self) -> bool:
        return self.requested_sim or not self.mt5_connected

    def _init_mt5(self) -> bool:
        if mt5 is None:
            return False
        init_kwargs: dict[str, Any] = {}
        mt5_path = os.getenv("MT5_PATH", "").strip()
        if mt5_path:
            init_kwargs["path"] = mt5_path

        if not mt5.initialize(**init_kwargs):
            return False

        login_raw = os.getenv("MT5_LOGIN", "").strip()
        password = os.getenv("MT5_PASSWORD", "").strip()
        server = os.getenv("MT5_SERVER", "").strip()
        if login_raw and password and server:
            try:
                target_login = int(login_raw)
                acc = mt5.account_info()
                already_logged = acc is not None and acc.login == target_login and acc.server == server
                if not already_logged and not mt5.login(target_login, password=password, server=server):
                    return False
            except ValueError:
                return False

        for spec in INSTRUMENTS:
            for cand in spec.candidates:
                if mt5.symbol_select(cand, True) and mt5.symbol_info_tick(cand) is not None:
                    self.resolved_symbols[spec.key] = cand
                    logger.info("Simbol MT5 [%s] -> %s", spec.key, cand)
                    break
        return True

    def shutdown(self) -> None:
        if self.mt5_connected and mt5 is not None:
            mt5.shutdown()
            self.mt5_connected = False

    def get_account_info(self) -> AccountInfo:
        if not self.simulation_mode and mt5 is not None:
            acc = mt5.account_info()
            pos = int(mt5.positions_total() or 0)
            if acc is not None:
                return AccountInfo(
                    login=int(acc.login),
                    server=str(acc.server),
                    currency=str(acc.currency),
                    balance=float(acc.balance),
                    equity=float(acc.equity),
                    profit=float(acc.profit),
                    margin=float(acc.margin),
                    margin_free=float(acc.margin_free),
                    positions=pos,
                )
        return AccountInfo(
            login=159027670,
            server="Exness-MT5Real20",
            currency="USC",
            balance=11404.70,
            equity=11404.70,
            profit=0.0,
            margin=0.0,
            margin_free=11404.70,
            positions=0,
        )

    def get_all_snapshots(self) -> tuple[dict[str, MarketSnapshot], AccountInfo]:
        account = self.get_account_info()
        snapshots: dict[str, MarketSnapshot] = {}
        for spec in INSTRUMENTS:
            snap: MarketSnapshot | None = None
            if not self.simulation_mode:
                snap = self._fetch_mt5_snapshot(spec, account)
            if snap is None:
                snap = self._sim_rooms[spec.key].step()
            snapshots[spec.key] = snap
        return snapshots, account

    def _fetch_mt5_snapshot(self, spec: InstrumentSpec, account: AccountInfo) -> MarketSnapshot | None:
        if mt5 is None:
            return None
        sym = self.resolved_symbols[spec.key]
        tick = mt5.symbol_info_tick(sym)
        if tick is None:
            return None

        m5 = self._rates_to_candles(mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M5, 0, 36))
        m15 = self._rates_to_candles(mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M15, 0, 28))
        if not m5 or not m15:
            return None

        bid = float(tick.bid)
        ask = float(tick.ask)
        mid = round((bid + ask) / 2.0, 2) if bid and ask else round(float(tick.last), 2)
        prev = self._prev_prices.get(spec.key, mid)
        self._prev_prices[spec.key] = mid

        return MarketSnapshot(
            spec=spec,
            symbol=sym,
            price=mid,
            bid=round(bid, 2),
            ask=round(ask, 2),
            spread=round(max(0.0, ask - bid), 2),
            prev_price=prev,
            m5_candles=m5,
            m15_candles=m15,
            mt5_connected=True,
            simulation_mode=False,
        )

    @staticmethod
    def _rates_to_candles(rates: Any) -> list[Candle]:
        if rates is None:
            return []
        return [
            Candle(
                time=int(r["time"]),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=int(r["tick_volume"]),
            )
            for r in rates
        ]
