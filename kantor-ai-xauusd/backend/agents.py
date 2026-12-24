"""Multi-room AI orchestration for XAUUSD, BTCUSD, and USOIL (M15 & M5)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass
from typing import Any

from .market_data import (
    INSTRUMENTS,
    Candle,
    InstrumentSpec,
    MarketDataProvider,
    MarketSnapshot,
    NewsCalendarProvider,
    NewsState,
)

logger = logging.getLogger(__name__)

try:
    from google import genai  # type: ignore
except ImportError:
    genai = None  # pragma: no cover


@dataclass
class AnalystResult:
    bias: str  # "BULLISH" | "BEARISH"
    confidence: int
    speech: str


@dataclass
class ZoneHunterResult:
    zone_type: str  # "buy" | "sell"
    zone_low: float
    zone_high: float
    pips_away: float
    zone_identified: bool
    price_in_zone: bool
    liquidity_swept: bool
    mss_confirmed: bool
    speech: str


@dataclass
class GuardResult:
    safe_to_trade: bool
    upcoming_event: str | None
    minutes_to_event: int | None
    speech: str


@dataclass
class BossResult:
    ready_to_entry: bool
    status_label: str
    speech: str


class RoomAgentAnalyzer:
    """Independent 4-agent ICT/SMC team for a single trading instrument room."""

    def __init__(self, spec: InstrumentSpec, genai_client: Any, gemini_model: str) -> None:
        self.spec = spec
        self._genai_client = genai_client
        self._gemini_model = gemini_model
        self._gemini_note: str | None = None
        self._gemini_bias_override: str | None = None
        self._touched_latch = False
        self._last_zone_key: tuple[float, float] | None = None

    async def refresh_gemini(self, snap: MarketSnapshot) -> None:
        if self._genai_client is None:
            return
        recent_m15 = [c.to_dict() for c in snap.m15_candles[-8:]]
        recent_m5 = [c.to_dict() for c in snap.m5_candles[-8:]]
        prompt = (
            f"Kamu adalah Analis senior {self.spec.key} metode ICT/SMC khusus timeframe M15 dan M5. "
            f"Harga saat ini {snap.price}. Data 8 candle M15 terakhir: {json.dumps(recent_m15)}. "
            f"Data 8 candle M5 terakhir: {json.dumps(recent_m5)}. "
            "Berikan analisa struktur pasar yang detail (arah tren M15, level swing/likuiditas, dan fokus M5). "
            "Jawab JSON valid saja tanpa markdown: "
            '{"bias": "BULLISH" atau "BEARISH", "note": "analisa detail 14-22 kata bahasa Indonesia"}.'
        )
        try:
            resp = await asyncio.to_thread(
                self._genai_client.models.generate_content,
                model=self._gemini_model,
                contents=prompt,
            )
            text = (resp.text or "").strip().strip("`")
            if text.startswith("json"):
                text = text[4:].strip()
            data = json.loads(text)
            b = str(data.get("bias", "")).upper()
            if b in ("BULLISH", "BEARISH"):
                self._gemini_bias_override = b
            note = str(data.get("note", "")).strip()
            if note:
                self._gemini_note = note[:165]
        except Exception as exc:
            logger.debug("Gemini insight fallback [%s]: %s", self.spec.key, exc)

    def evaluate(
        self, snap: MarketSnapshot, news_state: NewsState, tick: int
    ) -> dict[str, Any]:
        analyst = self._run_analyst(snap)
        hunter = self._run_zone_hunter(snap, analyst.bias)
        guard = self._run_guard(news_state)
        boss = self._run_boss(snap, analyst, hunter, guard)

        dir_label = hunter.zone_type
        bias_aligned = (
            (analyst.bias == "BULLISH" and dir_label == "buy")
            or (analyst.bias == "BEARISH" and dir_label == "sell")
        )

        checklist = [
            {
                "id": 1,
                "label": f"Bias M15 searah zona {dir_label}",
                "done": bias_aligned,
                "agent": "ANALIS",
            },
            {
                "id": 2,
                "label": f"Zona {dir_label} M15 teridentifikasi",
                "done": hunter.zone_identified,
                "agent": "PEMBURU",
            },
            {
                "id": 3,
                "label": "Harga sudah sentuh zona",
                "done": hunter.price_in_zone,
                "agent": "PEMBURU",
            },
            {
                "id": 4,
                "label": "Likuiditas sudah disapu",
                "done": hunter.liquidity_swept,
                "agent": "PEMBURU",
            },
            {
                "id": 5,
                "label": "Tidak ada berita besar dekat",
                "done": guard.safe_to_trade,
                "agent": "SATPAM",
            },
            {
                "id": 6,
                "label": "MSS di M5 -> entry otomatis",
                "done": boss.ready_to_entry,
                "agent": "BOS",
            },
        ]

        plan = self._calc_sl_tp(dir_label, hunter.zone_low, hunter.zone_high)
        active_speaker = self._choose_active_speaker(tick, guard, boss)
        headline = (
            f"ENTRY {dir_label.upper()} {self.spec.key} • Zona {hunter.zone_low:.2f}-{hunter.zone_high:.2f}"
            if boss.ready_to_entry
            else f"{self.spec.key}: Menunggu zona {dir_label} {hunter.zone_low:.2f}-{hunter.zone_high:.2f}"
        )

        return {
            "id": self.spec.key,
            "title": self.spec.title,
            "accent": self.spec.accent,
            "symbol": snap.symbol,
            "price": snap.price,
            "bid": snap.bid,
            "ask": snap.ask,
            "spread": snap.spread,
            "prev_price": snap.prev_price,
            "bias_m15": analyst.bias,
            "timeframes": "M5 & M15",
            "zone": {
                "type": dir_label.upper(),
                "low": hunter.zone_low,
                "high": hunter.zone_high,
                "pips_away": hunter.pips_away,
            },
            "plan": plan,
            "target_headline": headline,
            "m15_candles": [c.to_dict() for c in snap.m15_candles[-24:]],
            "checklist": checklist,
            "active_speaker": active_speaker,
            "agents": {
                "ANALIS": {
                    "id": "ANALIS",
                    "name": f"Analis {self.spec.key}",
                    "status": f"BIAS {analyst.bias}",
                    "speech": analyst.speech,
                    "active": active_speaker == "ANALIS",
                },
                "PEMBURU": {
                    "id": "PEMBURU",
                    "name": f"Pemburu {self.spec.key}",
                    "status": "MSS OK" if hunter.mss_confirmed else (
                        "SWEEP OK" if hunter.liquidity_swept else "SCANNING"
                    ),
                    "speech": hunter.speech,
                    "active": active_speaker == "PEMBURU",
                },
                "SATPAM": {
                    "id": "SATPAM",
                    "name": f"Satpam {self.spec.key}",
                    "status": "AMAN" if guard.safe_to_trade else "NEWS ALERT",
                    "speech": guard.speech,
                    "active": active_speaker == "SATPAM",
                },
                "BOS": {
                    "id": "BOS",
                    "name": f"Bos {self.spec.key}",
                    "status": boss.status_label,
                    "speech": boss.speech,
                    "active": active_speaker == "BOS",
                },
            },
            "sim_phase": snap.sim_phase,
        }

    def _run_analyst(self, snap: MarketSnapshot) -> AnalystResult:
        if snap.simulation_mode:
            bias = snap.sim_bias
        else:
            bias = self._compute_m15_bias(snap.m15_candles)
            if self._gemini_bias_override:
                bias = self._gemini_bias_override

        closes_m15 = [c.close for c in snap.m15_candles]
        ema5 = sum(closes_m15[-5:]) / max(1, min(5, len(closes_m15)))
        ema15 = sum(closes_m15[-15:]) / max(1, min(15, len(closes_m15)))
        hi_m15 = max((c.high for c in snap.m15_candles[-12:]), default=snap.price)
        lo_m15 = min((c.low for c in snap.m15_candles[-12:]), default=snap.price)
        delta_ema = ema5 - ema15

        default_speech = (
            f"Analisa M15 {self.spec.key} {bias}: EMA5 ({ema5:.2f}) "
            f"{'di atas' if delta_ema >= 0 else 'di bawah'} EMA15 ({ema15:.2f}), "
            f"swing {lo_m15:.2f}-{hi_m15:.2f}. Fokus konfirmasi M5 untuk {'BUY' if bias == 'BULLISH' else 'SELL'}."
        )
        return AnalystResult(bias=bias, confidence=87, speech=self._gemini_note or default_speech)

    def _run_zone_hunter(self, snap: MarketSnapshot, bias: str) -> ZoneHunterResult:
        zone_type = "buy" if bias == "BULLISH" else "sell"
        if snap.simulation_mode:
            z_low, z_high = snap.sim_zone
            if self._last_zone_key != (z_low, z_high):
                self._last_zone_key = (z_low, z_high)
                self._touched_latch = False
            if snap.price <= z_high and snap.sim_phase in ("IN_ZONE", "LIQUIDITY_SWEPT", "MSS_CONFIRMED", "ENTRY_ACTIVE"):
                self._touched_latch = True
            swept = snap.sim_liquidity_swept
            mss = snap.sim_mss_confirmed
        else:
            z_low, z_high = self._detect_m15_zone(snap.m15_candles, zone_type)
            if self._last_zone_key != (z_low, z_high):
                self._last_zone_key = (z_low, z_high)
                self._touched_latch = False
            recent_entered = any(c.low <= z_high and c.high >= z_low for c in snap.m15_candles[-4:])
            if z_low <= snap.price <= z_high or recent_entered:
                self._touched_latch = True
            swept = self._touched_latch and self._detect_liquidity_sweep(snap.m5_candles, z_low, z_high, zone_type)
            mss = swept and self._detect_m5_mss(snap.m5_candles, zone_type)

        pips = self._calc_pips_to_zone(snap.price, z_low, z_high)
        plan = self._calc_sl_tp(zone_type, z_low, z_high)

        if mss:
            speech = (
                f"MSS M5 {self.spec.key} valid di zona {z_low:.2f}-{z_high:.2f}! "
                f"Entry {plan['entry']:.2f} | SL {plan['sl']:.2f} | TP {plan['tp']:.2f}."
            )
        elif swept:
            speech = (
                f"Sweep likuiditas {self.spec.key} selesai di {z_low:.2f}-{z_high:.2f}. "
                f"Menunggu candle M5 menutup break struktur (MSS) ke {plan['entry']:.2f}."
            )
        elif self._touched_latch:
            speech = (
                f"Harga {self.spec.key} menguji zona OB/FVG M15 ({z_low:.2f}-{z_high:.2f}). "
                f"Pantau liquidity sweep & wick penolakan pada M5."
            )
        else:
            speech = (
                f"Zona {zone_type.upper()} {self.spec.key} M15 di {z_low:.2f}-{z_high:.2f} "
                f"(jarak {pips:.1f} pips) | SL {plan['sl']:.2f} / TP {plan['tp']:.2f}."
            )

        return ZoneHunterResult(
            zone_type=zone_type,
            zone_low=z_low,
            zone_high=z_high,
            pips_away=pips,
            zone_identified=True,
            price_in_zone=self._touched_latch,
            liquidity_swept=swept,
            mss_confirmed=mss,
            speech=speech,
        )

    def _run_guard(self, news_state: NewsState) -> GuardResult:
        safe = not news_state.has_high_impact_near
        if safe:
            if news_state.upcoming_event and news_state.minutes_to_event is not None:
                speech = (
                    f"Filter news {self.spec.key} aman: rilis USD High Impact terdekat "
                    f"({news_state.upcoming_event}) masih {news_state.minutes_to_event}m lagi."
                )
            else:
                speech = (
                    f"Kalender ekonomi USD bersih untuk {self.spec.key}: tidak ada berita besar "
                    "60 menit ke depan. Kondisi eksekusi M15/M5 kondusif."
                )
        else:
            speech = (
                f"WASPADA NEWS {self.spec.key}: {news_state.upcoming_event or 'USD High Impact'} "
                f"dalam {news_state.minutes_to_event}m! Tahan entry sementara."
            )
        return GuardResult(
            safe_to_trade=safe,
            upcoming_event=news_state.upcoming_event,
            minutes_to_event=news_state.minutes_to_event,
            speech=speech,
        )

    def _run_boss(
        self,
        snap: MarketSnapshot,
        analyst: AnalystResult,
        hunter: ZoneHunterResult,
        guard: GuardResult,
    ) -> BossResult:
        bias_ok = (analyst.bias == "BULLISH" and hunter.zone_type == "buy") or (
            analyst.bias == "BEARISH" and hunter.zone_type == "sell"
        )
        all_ready = (
            bias_ok
            and hunter.zone_identified
            and hunter.price_in_zone
            and hunter.liquidity_swept
            and guard.safe_to_trade
            and hunter.mss_confirmed
        )
        plan = self._calc_sl_tp(hunter.zone_type, hunter.zone_low, hunter.zone_high)

        if all_ready:
            status = "ENTRY AKTIF" if snap.sim_phase == "ENTRY_ACTIVE" else "SIAP ENTRY"
            speech = (
                f"6/6 syarat {self.spec.key} valid! Eksekusi {hunter.zone_type.upper()} {plan['entry']:.2f} "
                f"| SL {plan['sl']:.2f} | TP {plan['tp']:.2f} (RR {plan['rr']})."
            )
        elif not guard.safe_to_trade:
            status = "HOLD NEWS"
            speech = f"Entry {self.spec.key} ditahan karena berita USD High Impact."
        elif hunter.liquidity_swept:
            status = "TUNGGU MSS"
            speech = (
                f"5/6 syarat {self.spec.key} terpenuhi. Menunggu konfirmasi akhir MSS M5 untuk "
                f"{hunter.zone_type.upper()} {plan['entry']:.2f} (SL {plan['sl']:.2f} | TP {plan['tp']:.2f})."
            )
        else:
            status = "STANDBY"
            speech = (
                f"Rencana {self.spec.key} {hunter.zone_type.upper()} di {plan['entry']:.2f} "
                f"| SL {plan['sl']:.2f} (-{plan['sl_pips']}p) | TP {plan['tp']:.2f} (+{plan['tp_pips']}p)."
            )
        return BossResult(ready_to_entry=all_ready, status_label=status, speech=speech)

    @staticmethod
    def _choose_active_speaker(tick: int, guard: GuardResult, boss: BossResult) -> str:
        if not guard.safe_to_trade:
            return "SATPAM"
        if boss.ready_to_entry and (tick % 6) < 4:
            return "BOS"
        cycle = ["ANALIS", "PEMBURU", "SATPAM", "BOS"]
        return cycle[(tick // 3) % len(cycle)]

    def _calc_sl_tp(self, zone_type: str, z_low: float, z_high: float) -> dict[str, Any]:
        entry = round((z_low + z_high) / 2.0, 2)
        buf = self.spec.sl_buffer
        if zone_type == "buy":
            sl = round(z_low - buf, 2)
            risk = max(self.spec.min_risk, entry - sl)
            tp = round(entry + risk * 2.0, 2)
        else:
            sl = round(z_high + buf, 2)
            risk = max(self.spec.min_risk, sl - entry)
            tp = round(entry - risk * 2.0, 2)
        return {
            "direction": zone_type.upper(),
            "entry": entry,
            "sl": sl,
            "tp": tp,
            "sl_pips": round(abs(entry - sl) / self.spec.pip_unit, 1),
            "tp_pips": round(abs(tp - entry) / self.spec.pip_unit, 1),
            "rr": "1:2",
        }

    def _calc_pips_to_zone(self, price: float, low: float, high: float) -> float:
        if low <= price <= high:
            return 0.0
        dist = (price - high) if price > high else (low - price)
        return round(dist / self.spec.pip_unit, 1)

    @staticmethod
    def _compute_m15_bias(candles: list[Candle]) -> str:
        if len(candles) < 10:
            return "BULLISH"
        closes = [c.close for c in candles]
        fast = sum(closes[-5:]) / 5.0
        slow = sum(closes[-15:]) / min(15, len(closes))
        return "BULLISH" if fast >= slow else "BEARISH"

    def _detect_m15_zone(self, candles: list[Candle], zone_type: str) -> tuple[float, float]:
        if len(candles) < 5:
            low = round(self.spec.sim_base - self.spec.zone_offset, 2)
            return (low, round(low + self.spec.zone_min_width, 2))
        last_close = candles[-1].close
        w = self.spec.zone_min_width
        if zone_type == "buy":
            bases = [c for c in candles[-20:-2] if c.close > c.open]
            if bases:
                c = bases[-1]
                low = round(min(c.low, c.open), 2)
                high = round(max(c.open + (c.close - c.open) * 0.5, low + w), 2)
                return (low, high)
            return (round(last_close - w * 2, 2), round(last_close - w, 2))
        bases = [c for c in candles[-20:-2] if c.close < c.open]
        if bases:
            c = bases[-1]
            high = round(max(c.high, c.open), 2)
            low = round(min(c.open - (c.open - c.close) * 0.5, high - w), 2)
            return (low, high)
        return (round(last_close + w, 2), round(last_close + w * 2, 2))

    @staticmethod
    def _detect_liquidity_sweep(candles: list[Candle], z_low: float, z_high: float, zone_type: str) -> bool:
        recent = candles[-6:]
        if not recent:
            return False
        if zone_type == "buy":
            return any(c.low < z_low and c.close >= z_low for c in recent)
        return any(c.high > z_high and c.close <= z_high for c in recent)

    @staticmethod
    def _detect_m5_mss(candles: list[Candle], zone_type: str) -> bool:
        if len(candles) < 6:
            return False
        prev_high = max(c.high for c in candles[-6:-1])
        prev_low = min(c.low for c in candles[-6:-1])
        last = candles[-1]
        return last.close > prev_high if zone_type == "buy" else last.close < prev_low


class MultiAgentOffice:
    """Runs 3 independent AI office rooms (XAUUSD, BTCUSD, USOIL) concurrently."""

    def __init__(self, market: MarketDataProvider, news: NewsCalendarProvider) -> None:
        self.market = market
        self.news = news
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        self._genai_client = (
            genai.Client(api_key=self.gemini_api_key)
            if (genai is not None and self.gemini_api_key)
            else None
        )
        self._rooms: dict[str, RoomAgentAnalyzer] = {
            spec.key: RoomAgentAnalyzer(spec, self._genai_client, self.gemini_model)
            for spec in INSTRUMENTS
        }
        self._tick = 0
        self._last_gemini_call = 0.0
        self._gemini_idx = 0

    @property
    def gemini_enabled(self) -> bool:
        return self._genai_client is not None

    async def evaluate_tick(self) -> dict[str, Any]:
        self._tick += 1
        snapshots, account = self.market.get_all_snapshots()
        news_state = await self.news.check_usd_high_impact(window_minutes=60)

        # Rotate Gemini Flash refresh smoothly across the 3 pairs every ~20s
        now = time.time()
        if self._genai_client is not None and (now - self._last_gemini_call > 20.0):
            self._last_gemini_call = now
            spec = INSTRUMENTS[self._gemini_idx % len(INSTRUMENTS)]
            self._gemini_idx += 1
            await self._rooms[spec.key].refresh_gemini(snapshots[spec.key])

        room_payloads = [
            self._rooms[spec.key].evaluate(snapshots[spec.key], news_state, self._tick + idx)
            for idx, spec in enumerate(INSTRUMENTS)
        ]

        # Auto-focus cycle across 3 rooms (~8s each) for livestreaming
        focused_idx = (self._tick // 7) % len(room_payloads)
        focused = room_payloads[focused_idx]

        return {
            "rooms": room_payloads,
            "focused_room": focused["id"],
            # Top-level summary mirrors focused room for convenience
            "symbol": focused["symbol"],
            "price": focused["price"],
            "bias_m15": focused["bias_m15"],
            "timeframes": "M5 & M15",
            "zone": focused["zone"],
            "plan": focused["plan"],
            "target_headline": focused["target_headline"],
            "m15_candles": focused["m15_candles"],
            "checklist": focused["checklist"],
            "active_speaker": focused["active_speaker"],
            "agents": focused["agents"],
            "news": {
                "safe": news_state.has_high_impact_near is False,
                "upcoming_event": news_state.upcoming_event,
                "minutes_to_event": news_state.minutes_to_event,
            },
            "account": account.to_dict(),
            "meta": {
                "simulation_mode": self.market.simulation_mode,
                "mt5_connected": self.market.mt5_connected,
                "gemini_enabled": self.gemini_enabled,
                "room_count": len(room_payloads),
            },
        }
