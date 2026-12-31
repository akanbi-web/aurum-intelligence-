"""AURUM V5 Donchian breakout signal rules.

All inputs must be chronologically ordered candles. The caller is responsible
for supplying completed candles only. No order execution is performed here.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

Candle = dict[str, Any]


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1)
    value = sum(values[:period]) / period
    for item in values[period:]:
        value = alpha * item + (1 - alpha) * value
    return value


def _tr(candles: list[Candle]) -> list[float]:
    out = []
    for i, c in enumerate(candles):
        high, low = float(c["high"]), float(c["low"])
        previous_close = float(candles[i - 1]["close"]) if i else float(c["close"])
        out.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    return out


def _wilder(values: list[float], period: int) -> list[float | None]:
    if len(values) < period:
        return [None] * len(values)
    out: list[float | None] = [None] * len(values)
    current = sum(values[:period]) / period
    out[period - 1] = current
    for i in range(period, len(values)):
        current = (current * (period - 1) + values[i]) / period
        out[i] = current
    return out


def _atr(candles: list[Candle], period: int = 14) -> float | None:
    values = _wilder(_tr(candles), period)
    return values[-1] if values and values[-1] is not None else None


def _adx(candles: list[Candle], period: int = 14) -> float | None:
    if len(candles) < period * 2 + 1:
        return None
    plus_dm, minus_dm = [], []
    for i in range(1, len(candles)):
        up = float(candles[i]["high"]) - float(candles[i - 1]["high"])
        down = float(candles[i - 1]["low"]) - float(candles[i]["low"])
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
    tr = _tr(candles)[1:]
    smooth_tr = _wilder(tr, period)
    smooth_plus = _wilder(plus_dm, period)
    smooth_minus = _wilder(minus_dm, period)
    dx: list[float | None] = []
    for i in range(len(tr)):
        if smooth_tr[i] in (None, 0) or smooth_plus[i] is None or smooth_minus[i] is None:
            dx.append(None)
            continue
        pdi = 100 * smooth_plus[i] / smooth_tr[i]
        mdi = 100 * smooth_minus[i] / smooth_tr[i]
        denom = pdi + mdi
        dx.append(100 * abs(pdi - mdi) / denom if denom else 0.0)
    valid_dx = [v for v in dx if v is not None]
    if len(valid_dx) < period:
        return None
    adx = sum(valid_dx[:period]) / period
    for value in valid_dx[period:]:
        adx = (adx * (period - 1) + value) / period
    return adx


def _session_pass(signal_close_time: datetime) -> bool:
    """Research window is half-open: 12:00 UTC inclusive, 21:00 UTC exclusive."""
    utc_time = signal_close_time.astimezone(timezone.utc)
    return 12 <= utc_time.hour < 21


def _parse_time(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result.astimezone(timezone.utc)


def closed_candles(candles: list[Candle], interval: timedelta, now: datetime) -> list[Candle]:
    now = now.astimezone(timezone.utc)
    return [c for c in candles if _parse_time(str(c["datetime"])) + interval <= now]


def analyse_donchian(
    h4: list[Candle],
    h1: list[Candle],
    m15: list[Candle],
    m30: list[Candle] | None = None,
) -> dict[str, Any]:
    """Return a closed-candle signal checklist; never guesses an entry price."""
    if len(h4) < 200 or len(h1) < 60 or len(m15) < 2:
        return {
            "strategy": "AURUM V5 H1 Donchian Breakout",
            "decision": "NO TRADE",
            "status": "INSUFFICIENT_DATA",
            "reasons": ["Need at least 200 H4, 60 H1 and 2 M15 completed candles."],
        }

    h4_closes = [float(c["close"]) for c in h4]
    ema50, ema200 = _ema(h4_closes, 50), _ema(h4_closes, 200)
    last_h4 = h4_closes[-1]
    bullish = ema50 is not None and ema200 is not None and ema50 > ema200 and last_h4 > ema50 and last_h4 > ema200
    bearish = ema50 is not None and ema200 is not None and ema50 < ema200 and last_h4 < ema50 and last_h4 < ema200
    trend = "BULLISH" if bullish else "BEARISH" if bearish else "NEUTRAL"

    # Exclude the breakout candle itself from the 40-bar Donchian channel.
    channel = h1[-41:-1]
    breakout = h1[-1]
    upper = max(float(c["high"]) for c in channel)
    lower = min(float(c["low"]) for c in channel)
    close = float(breakout["close"])
    adx = _adx(h1, 14)
    atr = _atr(h1, 14)
    direction = "BUY" if close > upper else "SELL" if close < lower else None
    signal_close_time = _parse_time(str(breakout["datetime"])) + timedelta(hours=1)
    session_pass = _session_pass(signal_close_time)

    reasons = []
    if trend == "NEUTRAL":
        reasons.append("H4 EMA50/EMA200 trend filter is not aligned.")
    if direction is None:
        reasons.append("Latest completed H1 candle has not broken the prior 40-candle channel.")
    if adx is None or adx <= 22:
        reasons.append("H1 ADX(14) is not above 22.")
    if direction and ((direction == "BUY" and not bullish) or (direction == "SELL" and not bearish)):
        reasons.append("H1 breakout direction conflicts with the H4 trend filter.")
    if atr is None or atr <= 0:
        reasons.append("H1 ATR(14) is unavailable.")
    if not session_pass:
        reasons.append("H1 breakout closed outside the tested UTC window (12:00 inclusive, 21:00 exclusive).")

    valid = (
        direction is not None
        and ((direction == "BUY" and bullish) or (direction == "SELL" and bearish))
        and adx is not None and adx > 22
        and atr is not None and atr > 0
        and session_pass
    )

    # M30 is deliberately context-only until a separate ablation test proves
    # that using it as a gate improves out-of-sample expectancy.
    m30_context = "UNAVAILABLE"
    if m30 and len(m30) >= 2:
        latest30 = m30[-1]
        m30_context = "BULLISH" if float(latest30["close"]) > float(latest30["open"]) else (
            "BEARISH" if float(latest30["close"]) < float(latest30["open"]) else "FLAT"
        )

    return {
        "strategy": "AURUM V5 H1 Donchian Breakout",
        "decision": direction if valid else "NO TRADE",
        "status": "SETUP_CONFIRMED_WAIT_FOR_NEXT_M15_OPEN" if valid else "FILTERS_NOT_PASSED",
        "checklist": {
            "h4_trend": {"value": trend, "pass": (direction == "BUY" and bullish) or (direction == "SELL" and bearish) if direction else False},
            "h1_donchian_40": {"direction": direction or "NO_BREAKOUT", "upper": upper, "lower": lower, "pass": direction is not None},
            "h1_adx14": {"value": round(adx, 3) if adx is not None else None, "threshold": 22, "pass": adx is not None and adx > 22},
            "h1_atr14": {"value": round(atr, 5) if atr is not None else None, "pass": atr is not None and atr > 0},
            "signal_session_utc": {"close_time": signal_close_time.isoformat(), "window": "12:00 inclusive, 21:00 exclusive UTC", "pass": session_pass},
            "m30_context_only": m30_context,
        },
        "risk_template": {
            "stop_distance": round(3 * atr, 5) if valid else None,
            "target_distance": round(12 * atr, 5) if valid else None,
            "reward_to_risk": 4.0 if valid else None,
            "entry": None,
            "note": "Entry is the next M15 candle open after the H1 breakout closes. This analysis endpoint does not fabricate a future/open price.",
        },
        "reasons": reasons if reasons else ["All strategy filters passed; wait for the next M15 candle open."],
        "limitations": [
            "M30 is informational only and does not alter the signal.",
            "No broker lot sizing, order placement, spread guarantee or slippage guarantee.",
            "A signal is not proof of profitability; paper-trade and validate independently.",
        ],
    }



def apply_next_m15_entry(
    result: dict[str, Any],
    h1: list[Candle],
    m15_raw: list[Candle],
    now: datetime,
    *,
    entry_window_seconds: int = 60,
) -> dict[str, Any]:
    """Attach an entry only when the next M15 bar has just opened.

    If the first minute of that bar has passed, the setup is discarded rather
    than backdating an entry to a price the user could no longer obtain.
    """
    if result.get("decision") not in ("BUY", "SELL"):
        return result
    if not h1 or not m15_raw:
        result["decision"] = "NO TRADE"
        result["status"] = "ENTRY_DATA_MISSING"
        result["reasons"] = ["Could not verify the next M15 candle open."]
        return result

    h1_close_time = _parse_time(str(h1[-1]["datetime"])) + timedelta(hours=1)
    next_bar = next(
        (bar for bar in m15_raw if _parse_time(str(bar["datetime"])) == h1_close_time),
        None,
    )
    age = (now.astimezone(timezone.utc) - h1_close_time).total_seconds()
    if next_bar is None or age < 0 or age > entry_window_seconds:
        result["decision"] = "NO TRADE"
        result["status"] = "ENTRY_WINDOW_MISSED"
        result["reasons"] = [
            "The next M15 candle open could not be executed inside the 60-second entry window. No late entry is issued."
        ]
        result["risk_template"].update({"entry": None, "stop_loss": None, "take_profit": None})
        return result

    entry = float(next_bar["open"])
    stop_distance = float(result["risk_template"]["stop_distance"])
    target_distance = float(result["risk_template"]["target_distance"])
    if result["decision"] == "BUY":
        stop, target = entry - stop_distance, entry + target_distance
    else:
        stop, target = entry + stop_distance, entry - target_distance
    result["risk_template"].update({
        "entry": round(entry, 5),
        "stop_loss": round(stop, 5),
        "take_profit": round(target, 5),
        "entry_candle_time": h1_close_time.isoformat(),
        "entry_window_seconds": entry_window_seconds,
    })
    result["status"] = "ENTRY_CONFIRMED"
    return result
