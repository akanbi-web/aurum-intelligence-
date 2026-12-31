from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Any


def _pivots(candles: list[dict[str, Any]], width: int = 2) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    highs: list[tuple[int, float]] = []
    lows: list[tuple[int, float]] = []
    for i in range(width, len(candles) - width):
        high = float(candles[i]["high"])
        low = float(candles[i]["low"])
        neighbours = candles[i - width:i] + candles[i + 1:i + width + 1]
        if all(high > float(x["high"]) for x in neighbours):
            highs.append((i, high))
        if all(low < float(x["low"]) for x in neighbours):
            lows.append((i, low))
    return highs, lows


def _bias(candles: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    highs, lows = _pivots(candles)
    if len(highs) < 2 or len(lows) < 2:
        return "NEUTRAL", {"reason": "Not enough confirmed swing points"}
    hh = highs[-1][1] > highs[-2][1]
    hl = lows[-1][1] > lows[-2][1]
    lh = highs[-1][1] < highs[-2][1]
    ll = lows[-1][1] < lows[-2][1]
    if hh and hl:
        return "BUY", {"structure": "Higher highs and higher lows"}
    if lh and ll:
        return "SELL", {"structure": "Lower highs and lower lows"}
    return "NEUTRAL", {"structure": "Mixed swing structure"}


def _levels(candles: list[dict[str, Any]], price: float) -> dict[str, Any]:
    highs, lows = _pivots(candles)
    supports = [v for _, v in lows if v < price]
    resistances = [v for _, v in highs if v > price]
    support = max(supports) if supports else None
    resistance = min(resistances) if resistances else None
    return {"support": support, "resistance": resistance}


def _engulfing(previous: dict[str, Any], latest: dict[str, Any], direction: str) -> bool:
    po, pc = float(previous["open"]), float(previous["close"])
    lo, lc = float(latest["open"]), float(latest["close"])
    if direction == "BUY":
        return pc < po and lc > lo and lo <= pc and lc >= po
    return pc > po and lc < lo and lo >= pc and lc <= po


def _session_status(now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    london = now.astimezone(ZoneInfo("Europe/London"))
    new_york = now.astimezone(ZoneInfo("America/New_York"))
    london_open = 8 <= london.hour < 17
    new_york_open = 8 <= new_york.hour < 17
    return {
        "active": london_open or new_york_open,
        "london": london_open,
        "new_york": new_york_open,
        "note": "Session hours use local market clocks; holidays and early closes are not modelled.",
    }


def _valid_trade_levels(direction: str, price: float, stop: float | None, target: float | None) -> bool:
    """Require stop and target to be on the correct sides of the reference price."""
    if stop is None or target is None:
        return False
    if direction == "BUY":
        return stop < price < target
    if direction == "SELL":
        return target < price < stop
    return False


def analyse_top_down(h4: list[dict[str, Any]], h1: list[dict[str, Any]], m15: list[dict[str, Any]], now: datetime | None = None) -> dict[str, Any]:
    if min(len(h4), len(h1), len(m15)) < 12:
        return {"decision": "NO TRADE", "reason": "Insufficient candle history", "required": "At least 12 candles per timeframe"}

    bias, structure = _bias(h4)
    current = float(m15[-1]["close"])
    levels = _levels(h1, current)
    zone_price = levels["support"] if bias == "BUY" else levels["resistance"] if bias == "SELL" else None
    direction = bias
    tapped = False
    confirmation = "NOT_CONFIRMED"
    confirmation_reason = "No clear 15m confirmation"
    stop = target = rr = None

    if direction in ("BUY", "SELL") and zone_price is not None:
        latest = m15[-1]
        candle_low, candle_high = float(latest["low"]), float(latest["high"])
        # A 0.15% proximity band is a screening tolerance, not a universal zone width.
        tolerance = abs(zone_price) * 0.0015
        tapped = candle_low <= zone_price + tolerance and candle_high >= zone_price - tolerance
        previous = m15[-2]
        highs, lows = _pivots(m15)
        if direction == "BUY":
            bos = bool(highs and float(latest["close"]) > highs[-1][1])
            rejection = tapped and float(latest["close"]) > float(latest["open"]) and (min(float(latest["open"]), float(latest["close"])) - candle_low) > (candle_high - max(float(latest["open"]), float(latest["close"])))
            engulf = _engulfing(previous, latest, "BUY")
            stop = zone_price - tolerance
            target = levels["resistance"]
        else:
            bos = bool(lows and float(latest["close"]) < lows[-1][1])
            rejection = tapped and float(latest["close"]) < float(latest["open"]) and (candle_high - max(float(latest["open"]), float(latest["close"]))) > (min(float(latest["open"]), float(latest["close"])) - candle_low)
            engulf = _engulfing(previous, latest, "SELL")
            stop = zone_price + tolerance
            target = levels["support"]
        if tapped and (bos or rejection or engulf):
            confirmation = "CONFIRMED"
            labels = [name for name, yes in (("15m_BOS", bos), ("rejection_wick", rejection), ("engulfing", engulf)) if yes]
            confirmation_reason = ", ".join(labels)
        else:
            confirmation_reason = "Zone tapped; confirmation missing" if tapped else "Price has not tapped the 1H level"

        # Only calculate a trade R:R after the zone tap and a valid 15m trigger.
        # Before that point there is no actionable entry price.
        if tapped and confirmation == "CONFIRMED":
            if _valid_trade_levels(direction, current, stop, target):
                risk = abs(current - stop)
                reward = abs(target - current)
                rr = round(reward / risk, 2) if risk > 0 else None
            else:
                confirmation_reason += "; invalid stop/target geometry, setup rejected"

    session = _session_status(now)
    decision = "NO TRADE"
    reasons = []
    if bias == "NEUTRAL":
        reasons.append("4H trend is not clear")
    if zone_price is None:
        reasons.append("No suitable 1H level found")
    if not tapped:
        reasons.append("Waiting for price to reach the 1H zone")
    if confirmation != "CONFIRMED":
        reasons.append("Waiting for 15m confirmation")
    if not session["active"]:
        reasons.append("Outside London/New York session window")
    if rr is None:
        reasons.append("Reward-to-risk not evaluated: waiting for a valid entry trigger and usable target, or stop/target geometry is invalid")
    elif rr < 2:
        reasons.append("Confirmed setup offers less than the required 1:2 reward-to-risk")
    if bias in ("BUY", "SELL") and tapped and confirmation == "CONFIRMED" and session["active"] and rr is not None and rr >= 2:
        decision = bias

    return {
        "decision": decision,
        "symbol_note": "Analysis only; no orders are placed.",
        "timeframes": {"trend": "4h", "levels": "1h", "confirmation": "15min"},
        "four_hour": {"bias": bias, **structure},
        "one_hour": {"support": levels["support"], "resistance": levels["resistance"], "selected_level": zone_price, "zone_tapped": tapped},
        "fifteen_minute": {"confirmation": confirmation, "evidence": confirmation_reason},
        "risk": {"reference_price": current, "stop_loss": stop if confirmation == "CONFIRMED" and tapped else None, "take_profit": target if confirmation == "CONFIRMED" and tapped else None, "reward_to_risk": rr, "status": "evaluated" if rr is not None else "pending_entry_confirmation", "minimum_reward_to_risk": 2, "levels_valid": _valid_trade_levels(direction, current, stop, target) if confirmation == "CONFIRMED" and tapped else False},
        "sessions": session,
        "reasons": reasons,
    }
