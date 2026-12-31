from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.analysis.top_down import analyse_top_down


INTERVALS = {"15min": timedelta(minutes=15), "1h": timedelta(hours=1), "4h": timedelta(hours=4)}


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _closed_before(candles: list[dict[str, Any]], interval: str, cutoff: datetime) -> list[dict[str, Any]]:
    duration = INTERVALS[interval]
    return [c for c in candles if _time(str(c["datetime"])) + duration <= cutoff]


def run_backtest(
    h4: list[dict[str, Any]],
    h1: list[dict[str, Any]],
    m15: list[dict[str, Any]],
    *,
    initial_equity: float = 10_000.0,
    risk_percent: float = 1.0,
    spread_price: float = 0.0,
    slippage_price: float = 0.0,
    commission_per_unit: float = 0.0,
) -> dict[str, Any]:
    """Replay the live top-down rules using only candles closed at each decision time."""
    if initial_equity <= 0 or not 0 < risk_percent <= 5:
        raise ValueError("initial_equity must be positive and risk_percent must be between 0 and 5")
    if min(spread_price, slippage_price, commission_per_unit) < 0:
        raise ValueError("spread_price, slippage_price and commission_per_unit cannot be negative")

    ordered = sorted(m15, key=lambda c: _time(str(c["datetime"])))
    equity = float(initial_equity)
    peak = equity
    max_drawdown = 0.0
    trades: list[dict[str, Any]] = []
    skipped = 0
    total_costs = 0.0
    gross_total_pnl = 0.0
    i = 0

    while i < len(ordered) - 1:
        signal_candle = ordered[i]
        decision_time = _time(str(signal_candle["datetime"])) + INTERVALS["15min"]
        h4_closed = _closed_before(h4, "4h", decision_time)
        h1_closed = _closed_before(h1, "1h", decision_time)
        m15_closed = ordered[: i + 1]
        if min(len(h4_closed), len(h1_closed), len(m15_closed)) < 12:
            i += 1
            continue

        analysis = analyse_top_down(h4_closed, h1_closed, m15_closed, now=decision_time)
        direction = analysis.get("decision")
        if direction not in ("BUY", "SELL"):
            i += 1
            continue

        entry = float(signal_candle["close"])
        stop = analysis["risk"].get("stop_loss")
        target = analysis["risk"].get("take_profit")
        if stop is None or target is None or entry == stop:
            skipped += 1
            i += 1
            continue

        risk_distance = abs(entry - float(stop))
        reward_distance = abs(float(target) - entry)
        if risk_distance <= 0 or reward_distance <= 0:
            skipped += 1
            i += 1
            continue

        risk_cash = equity * risk_percent / 100.0
        units = risk_cash / risk_distance
        exit_price = None
        outcome = "OPEN"
        exit_index = i + 1

        for j in range(i + 1, len(ordered)):
            bar = ordered[j]
            high, low = float(bar["high"]), float(bar["low"])
            if direction == "BUY":
                stop_hit, target_hit = low <= float(stop), high >= float(target)
            else:
                stop_hit, target_hit = high >= float(stop), low <= float(target)

            # If both levels are touched in one candle, assume the stop was hit first.
            if stop_hit:
                exit_price, outcome, exit_index = float(stop), "LOSS", j
                break
            if target_hit:
                exit_price, outcome, exit_index = float(target), "WIN", j
                break

        if exit_price is None:
            skipped += 1
            i += 1
            continue

        gross_pnl = (exit_price - entry) * units if direction == "BUY" else (entry - exit_price) * units
        # spread_price is the full quoted spread; slippage_price is per side.
        trade_costs = units * (spread_price + 2 * slippage_price + commission_per_unit)
        pnl = gross_pnl - trade_costs
        total_costs += trade_costs
        gross_total_pnl += gross_pnl
        equity += pnl
        peak = max(peak, equity)
        drawdown = (peak - equity) / peak * 100 if peak else 0.0
        max_drawdown = max(max_drawdown, drawdown)
        trades.append({
            "direction": direction,
            "entry_time": str(signal_candle["datetime"]),
            "exit_time": str(ordered[exit_index]["datetime"]),
            "entry": round(entry, 5),
            "stop_loss": round(float(stop), 5),
            "take_profit": round(float(target), 5),
            "exit": round(exit_price, 5),
            "outcome": outcome,
            "gross_pnl": round(gross_pnl, 2),
            "estimated_costs": round(trade_costs, 2),
            "pnl": round(pnl, 2),
            "equity_after": round(equity, 2),
            "reward_to_risk": round(reward_distance / risk_distance, 2),
        })
        i = exit_index + 1

    wins = sum(1 for trade in trades if trade["outcome"] == "WIN")
    losses = sum(1 for trade in trades if trade["outcome"] == "LOSS")
    gross_profit = sum(t["pnl"] for t in trades if t["pnl"] > 0)
    gross_loss = abs(sum(t["pnl"] for t in trades if t["pnl"] < 0))
    return {
        "status": "completed" if trades else "insufficient_trades",
        "method": "Historical candle replay; closed candles only; conservative stop-first same-candle handling",
        "assumptions": {
            "initial_equity": round(initial_equity, 2),
            "risk_per_trade_percent": risk_percent,
            "spread_price": spread_price,
            "slippage_price_per_side": slippage_price,
            "commission_per_unit_round_turn": commission_per_unit,
            "cost_model": "Costs are deducted from each closed trade; spread is full round-turn price spread and slippage is charged on entry and exit.",
            "position_sizing": "Abstract price-risk units only; NOT broker lots or executable XAU/USD size. Contract size, tick value, account currency and broker symbol specifications are required before real-money use.",
            "open_trades_at_end": "Excluded from closed-trade statistics",
        },
        "summary": {
            "candles_replayed": len(ordered),
            "trades": len(trades),
            "wins": wins,
            "losses": losses,
            "win_rate_percent": round(wins / len(trades) * 100, 2) if trades else 0.0,
            "gross_pnl_before_costs": round(gross_total_pnl, 2),
            "estimated_total_costs": round(total_costs, 2),
            "net_pnl": round(equity - initial_equity, 2),
            "ending_equity": round(equity, 2),
            "return_percent": round((equity / initial_equity - 1) * 100, 2),
            "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else None,
            "max_drawdown_percent": round(max_drawdown, 2),
            "skipped_unresolved_trades": skipped,
        },
        "trades": trades[-100:],
        "trade_list_truncated": len(trades) > 100,
        "warning": "Research only. No backtest guarantees future profitability. Position units are abstract price-risk units, not broker lots. Results depend on the cost assumptions supplied and do not model variable spreads, market impact, financing, gap fills, broker contract specifications or all data-quality effects.",
    }
