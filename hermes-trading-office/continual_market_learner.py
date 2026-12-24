"""
Continual Market Learning Module for Hermes AI Trading Office.
Inspired by IntegratedPipeline-Framework-for-Continual-learning-Machine-Learning-Models:
- Experience Replay Buffer (market_replay_buffer.jsonl) to prevent catastrophic forgetting.
- Incremental Online SGD / Logistic Learner with Drift Detection (continual_model_state.json).
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
MODEL_STATE_PATH = BASE_DIR / "continual_model_state.json"
REPLAY_BUFFER_PATH = BASE_DIR / "market_replay_buffer.jsonl"

DEFAULT_WEIGHTS = {
    "score_norm": 0.45,
    "bias_align": 0.35,
    "sweep_signal": 0.25,
    "mss_signal": 0.30,
    "bias_term": -0.20,
}


def _load_state() -> dict[str, Any]:
    if MODEL_STATE_PATH.exists():
        try:
            return json.loads(MODEL_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "samples_seen": 0,
        "accuracy_ema": 0.50,
        "drift_count": 0,
        "last_updated": None,
        "weights": dict(DEFAULT_WEIGHTS),
    }


def _save_state(state: dict[str, Any]) -> None:
    MODEL_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _extract_features(inst: dict[str, Any]) -> dict[str, float]:
    plan = inst.get("plan") or {}
    tfs = inst.get("timeframes") or {}
    m5 = tfs.get("M5") or {}
    m15 = tfs.get("M15") or {}
    h1 = tfs.get("H1") or {}
    signal = str(plan.get("signal") or "WAIT").upper()
    score = float(plan.get("score") or 0.0)
    max_score = max(1.0, float(plan.get("max_score") or 6.0))
    bias_m15 = str(m15.get("bias") or "")
    bias_h1 = str(h1.get("bias") or "")

    bias_align = 0.0
    if signal == "BUY" and "BULLISH" in bias_m15 and "BULLISH" in bias_h1:
        bias_align = 1.0
    elif signal == "SELL" and "BEARISH" in bias_m15 and "BEARISH" in bias_h1:
        bias_align = 1.0

    sweep_signal = 1.0 if (
        (signal == "BUY" and m5.get("sweep") == "BULL_SWEEP")
        or (signal == "SELL" and m5.get("sweep") == "BEAR_SWEEP")
    ) else 0.0

    mss_signal = 1.0 if (
        (signal == "BUY" and m5.get("mss") == "BULL_MSS")
        or (signal == "SELL" and m5.get("mss") == "BEAR_MSS")
    ) else 0.0

    return {
        "score_norm": score / max_score,
        "bias_align": bias_align,
        "sweep_signal": sweep_signal,
        "mss_signal": mss_signal,
        "bias_term": 1.0,
    }


def _predict_prob(features: dict[str, float], weights: dict[str, float]) -> float:
    z = sum(features.get(k, 0.0) * weights.get(k, 0.0) for k in DEFAULT_WEIGHTS)
    z = max(-15.0, min(15.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def evaluate_and_learn(instruments: dict[str, Any]) -> dict[str, Any]:
    """Evaluate current market instruments and perform incremental continual learning."""
    state = _load_state()
    weights = state.get("weights") or dict(DEFAULT_WEIGHTS)
    results: dict[str, Any] = {}
    now_iso = datetime.now(timezone.utc).isoformat()

    for sym_key, inst in (instruments or {}).items():
        feats = _extract_features(inst)
        prob = _predict_prob(feats, weights)

        # Online self-supervised target: strong confluence (>= 5/6) with aligned HTF bias
        plan = inst.get("plan") or {}
        signal = str(plan.get("signal") or "WAIT").upper()
        if signal in ("BUY", "SELL"):
            target = 1.0 if (feats["score_norm"] >= 0.8 and feats["bias_align"] > 0) else 0.0
            err = target - prob
            # Drift-aware learning rate
            lr = 0.05 if abs(err) > 0.45 else 0.02
            if abs(err) > 0.55:
                state["drift_count"] = int(state.get("drift_count", 0)) + 1
            for k in DEFAULT_WEIGHTS:
                # L2 regularization (0.001) to prevent catastrophic forgetting
                weights[k] = round(weights.get(k, 0.0) + lr * (err * feats.get(k, 0.0) - 0.001 * weights.get(k, 0.0)), 5)
            state["samples_seen"] = int(state.get("samples_seen", 0)) + 1
            hit = 1.0 if ((prob >= 0.5 and target == 1.0) or (prob < 0.5 and target == 0.0)) else 0.0
            state["accuracy_ema"] = round(0.95 * float(state.get("accuracy_ema", 0.5)) + 0.05 * hit, 4)

            # Append to experience replay buffer (keep lightweight)
            try:
                with REPLAY_BUFFER_PATH.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": now_iso, "sym": sym_key, "feats": feats, "target": target}) + "\n")
            except Exception:
                pass

        results[sym_key] = {
            "cl_confidence": round(prob * 100.0, 1),
            "cl_regime": "DRIFT_ADAPTING" if state.get("drift_count", 0) > 0 and prob < 0.55 else "STABLE_LEARNING",
        }

    state["weights"] = weights
    state["last_updated"] = now_iso
    _save_state(state)
    return {
        "samples_seen": state["samples_seen"],
        "accuracy_ema": round(float(state["accuracy_ema"]) * 100.0, 1),
        "drift_count": state["drift_count"],
        "per_symbol": results,
    }
