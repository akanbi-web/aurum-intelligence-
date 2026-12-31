from __future__ import annotations

from bisect import bisect_right
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from app.analysis.top_down import analyse_top_down


INTERVALS = {"15min": timedelta(minutes=15), "1h": timedelta(hours=1), "4h": timedelta(hours=4)}
ANALYSIS_LOOKBACKS = {"4h": 500, "1h": 500, "15min": 200}


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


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
    """Replay closed-candle signals with next-bar-open entries and conservative exits."""
    numeric_inputs = (initial_equity, risk_percent, spread_price, slippage_price, commission_per_unit)
    if not all(math.isfinite(float(value)) for value in numeric_inputs):
        raise ValueError("Backtest numeric inputs must be finite.")
    if initial_equity <= 0 or not 0 < risk_percent <= 5:
        raise ValueError("initial_equity must be positive and risk_percent must be between 0 and 5")
    if min(spread_price, slippage_price, commission_per_unit) < 0:
        raise ValueError("spread_price, slippage_price and commission_per_unit cannot be negative")

    h4_ordered = sorted(h4, key=lambda c: _time(str(c["datetime"])))
    h1_ordered = sorted(h1, key=lambda c: _time(str(c["datetime"])))
    ordered = sorted(m15, key=lambda c: _time(str(c["datetime"])))
    h4_close_times = [_time(str(c["datetime"])) + INTERVALS["4h"] for c in h4_ordered]
    h1_close_times = [_time(str(c["datetime"])) + INTERVALS["1h"] for c in h1_ordered]
    m15_times = [_time(str(c["datetime"])) for c in ordered]

    equity = float(initial_equity)
    peak = equity
    max_drawdown = 0.0
    trades: list[dict[str, Any]] = []
    skipped = 0
    total_costs = 0.0
    gross_total_pnl = 0.0
    i = 0

    while i < len(ordered) - 1:
        decision_time = m15_times[i] + INTERVALS["15min"]
        h4_count = bisect_right(h4_close_times, decision_time)
        h1_count = bisect_right(h1_close_times, decision_time)
        m15_start = max(0, i + 1 - ANALYSIS_LOOKBACKS["15min"])
        if min(h4_count, h1_count, i + 1 - m15_start) < 12:
            i += 1
            continue

        h4_window = h4_ordered[max(0, h4_count - ANALYSIS_LOOKBACKS["4h"]):h4_count]
        h1_window = h1_ordered[max(0, h1_count - ANALYSIS_LOOKBACKS["1h"]):h1_count]
        m15_window = ordered[m15_start:i + 1]
        analysis = analyse_top_down(h4_window, h1_window, m15_window, now=decision_time)
        direction = analysis.get("decision")
        if direction not in ("BUY", "SELL"):
            i += 1
            continue

        # A signal is known only after its 15m candle closes. Entry is the
        # next candle open, never the already-observed signal candle close.
        entry_index = i + 1
        entry_bar = ordered[entry_index]
        entry = float(entry_bar["open"])
        stop = analysis["risk"].get("stop_loss")
        target = analysis["risk"].get("take_profit")
        if stop is None or target is None or entry == float(stop):
            skipped += 1
            i += 1
            continue

        stop = float(stop)
        target = float(target)
        risk_distance = abs(entry - stop)
        reward_distance = abs(target - entry)
        try:
            minimum_rr = float(analysis.get("risk", {}).get("minimum_reward_to_risk", 2.0))
        except (TypeError, ValueError):
            minimum_rr = float("nan")
        if risk_distance <= 0 or reward_distance <= 0 or not math.isfinite(minimum_rr) or minimum_rr <= 0:
            skipped += 1
            i += 1
            continue
        if (direction == "BUY" and not stop < entry < target) or (direction == "SELL" and not target < entry < stop):
            # If the market opens beyond a planned level, the setup is no
            # longer valid at a sensible entry price; skip rather than invent
            # a fill or open a position after its stop was crossed.
            skipped += 1
            i += 1
            continue
        # Recheck the minimum reward/risk after the next-bar entry price is known.
        # A gap can turn a valid signal-close setup into a poor or invalid entry.
        if reward_distance / risk_distance < minimum_rr:
            skipped += 1
            i += 1
            continue

        risk_cash = equity * risk_percent / 100.0
        units = risk_cash / risk_distance
        exit_price = None
        outcome = "OPEN"
        exit_index = entry_index

        for j in range(entry_index, len(ordered)):
            bar = ordered[j]
            open_price = float(bar["open"])
            high, low = float(bar["high"]), float(bar["low"])

            if direction == "BUY":
                if open_price <= stop:
                    exit_price, outcome, exit_index = open_price, "LOSS_GAP", j
                    break
                if open_price >= target:
                    exit_price, outcome, exit_index = open_price, "WIN_GAP", j
                    break
                stop_hit, target_hit = low <= stop, high >= target
            else:
                if open_price >= stop:
                    exit_price, outcome, exit_index = open_price, "LOSS_GAP", j
                    break
                if open_price <= target:
                    exit_price, outcome, exit_index = open_price, "WIN_GAP", j
                    break
                stop_hit, target_hit = high >= stop, low <= target

            # Intrabar ordering is unknowable from OHLC bars; resolve ambiguity
            # pessimistically by assuming the stop is reached first.
            if stop_hit:
                exit_price, outcome, exit_index = stop, "LOSS", j
                break
            if target_hit:
                exit_price, outcome, exit_index = target, "WIN", j
                break

        if exit_price is None:
            skipped += 1
            i += 1
            continue

        gross_pnl = (exit_price - entry) * units if direction == "BUY" else (entry - exit_price) * units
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
            "signal_time": str(ordered[i]["datetime"]),
            "entry_time": str(entry_bar["datetime"]),
            "exit_time": str(ordered[exit_index]["datetime"]),
            "entry": round(entry, 5),
            "stop_loss": round(stop, 5),
            "take_profit": round(target, 5),
            "exit": round(exit_price, 5),
            "outcome": outcome,
            "net_outcome": "WIN" if pnl > 0 else "LOSS" if pnl < 0 else "BREAKEVEN",
            "gross_pnl": round(gross_pnl, 2),
            "estimated_costs": round(trade_costs, 2),
            "pnl": round(pnl, 2),
            "risk_cash_at_entry": round(risk_cash, 2),
            "r_multiple_after_costs": round(pnl / risk_cash, 4) if risk_cash else None,
            "equity_after": round(equity, 2),
            "reward_to_risk": round(reward_distance / risk_distance, 2),
        })
        i = exit_index + 1

    # Performance win/loss classification is based on realized net P&L,
    # not merely whether price touched the target before costs were deducted.
    wins = sum(1 for trade in trades if trade["pnl"] > 0)
    losses = sum(1 for trade in trades if trade["pnl"] < 0)
    winning_trades = [t["pnl"] for t in trades if t["pnl"] > 0]
    losing_trades = [t["pnl"] for t in trades if t["pnl"] < 0]
    net_wins = sum(winning_trades)
    net_losses = abs(sum(losing_trades))
    loss_streak = max_loss_streak = win_streak = max_win_streak = 0
    for trade in trades:
        if trade["pnl"] < 0:
            loss_streak += 1
            win_streak = 0
            max_loss_streak = max(max_loss_streak, loss_streak)
        elif trade["pnl"] > 0:
            win_streak += 1
            loss_streak = 0
            max_win_streak = max(max_win_streak, win_streak)
        else:
            loss_streak = win_streak = 0
    r_values = [t["r_multiple_after_costs"] for t in trades if t["r_multiple_after_costs"] is not None]
    cost_inputs_all_zero = spread_price == 0 and slippage_price == 0 and commission_per_unit == 0
    return {
        "status": "completed" if trades else "insufficient_trades",
        "method": "Closed-candle replay; next-bar-open entries; gap-aware exits; conservative stop-first same-candle handling",
        "assumptions": {
            "initial_equity": round(initial_equity, 2),
            "risk_per_trade_percent": risk_percent,
            "spread_price": spread_price,
            "slippage_price_per_side": slippage_price,
            "commission_per_unit_round_turn": commission_per_unit,
            "cost_inputs_all_zero": cost_inputs_all_zero,
            "cost_model": "Spread, two-sided slippage and commission are deducted using caller-supplied assumptions. Zero cost inputs are optimistic and unsuitable for judging live performance.",
            "position_sizing": "Abstract price-risk units only; NOT broker lots. Use /api/v1/risk/position-size with verified broker specifications for a broker-specific estimate.",
            "entry_model": "Signal is evaluated after a 15m candle closes; entry is the next 15m candle open.",
            "gap_model": "Stops/targets crossed by a later candle open are filled at that observed open. If the entry candle itself opens beyond a planned stop/target, the setup is skipped.",
            "analysis_lookbacks": ANALYSIS_LOOKBACKS,
            "open_trades_at_end": "Excluded from closed-trade statistics",
        },
        "history": {
            "m15_bars": len(ordered),
            "h1_bars": len(h1_ordered),
            "h4_bars": len(h4_ordered),
            "m15_oldest": ordered[0]["datetime"] if ordered else None,
            "m15_newest": ordered[-1]["datetime"] if ordered else None,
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
            "profit_factor_after_costs": round(net_wins / net_losses, 2) if net_losses else None,
            "expectancy_per_trade": round(sum(t["pnl"] for t in trades) / len(trades), 2) if trades else 0.0,
            "average_winning_trade": round(sum(winning_trades) / len(winning_trades), 2) if winning_trades else None,
            "average_losing_trade": round(sum(losing_trades) / len(losing_trades), 2) if losing_trades else None,
            "average_r_multiple_after_costs": round(sum(r_values) / len(r_values), 4) if r_values else None,
            "max_consecutive_losses": max_loss_streak,
            "max_consecutive_wins": max_win_streak,
            "max_drawdown_percent": round(max_drawdown, 2),
            "skipped_unresolved_trades": skipped,
        },
        "trades": trades[-100:],
        "trade_list_truncated": len(trades) > 100,
        "warning": "Research only. No backtest guarantees future profitability. Results depend on supplied costs and broker specifications. Variable spreads, market impact, financing, latency, partial fills, and full execution effects are not modelled. Zero cost assumptions materially overstate results.",
    }
