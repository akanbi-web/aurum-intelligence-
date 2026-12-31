from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any

from app.backtesting.engine import run_backtest


INTERVALS = {"m15": timedelta(minutes=15), "h1": timedelta(hours=1), "h4": timedelta(hours=4)}


def load_candles(path: Path, timeframe: str, now: datetime) -> list[dict[str, Any]]:
    duration = INTERVALS[timeframe]
    candles: list[dict[str, Any]] = []
    seen: set[datetime] = set()
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"timestamp", "open", "high", "low", "close"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError(f"{path} must contain timestamp,open,high,low,close columns")
        for row in reader:
            timestamp = datetime.fromtimestamp(int(row["timestamp"]) / 1000, tz=timezone.utc)
            values = {key: float(row[key]) for key in ("open", "high", "low", "close")}
            if not all(math.isfinite(value) for value in values.values()):
                raise ValueError(f"Non-finite OHLC value in {path}")
            if values["high"] < max(values["open"], values["close"], values["low"]):
                raise ValueError(f"Invalid high price in {path}")
            if values["low"] > min(values["open"], values["close"], values["high"]):
                raise ValueError(f"Invalid low price in {path}")
            if timestamp in seen:
                raise ValueError(f"Duplicate timestamp in {path}: {timestamp.isoformat()}")
            seen.add(timestamp)
            if timestamp + duration <= now:
                candles.append({"datetime": timestamp.isoformat(), **values})
    candles.sort(key=lambda item: item["datetime"])
    if not candles:
        raise ValueError(f"No completed candles available in {path}")
    return candles


def median_observed_spread(bid_path: Path, ask_path: Path, now: datetime) -> tuple[float, int]:
    def closes(path: Path) -> dict[int, float]:
        result: dict[int, float] = {}
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or not {"timestamp", "close"}.issubset(set(reader.fieldnames)):
                raise ValueError(f"{path} must contain timestamp and close columns")
            for row in reader:
                timestamp = int(row["timestamp"])
                candle_time = datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc)
                if candle_time + INTERVALS["m15"] <= now:
                    value = float(row["close"])
                    if not math.isfinite(value):
                        raise ValueError(f"Non-finite close in {path}")
                    result[timestamp] = value
        return result

    bid, ask = closes(bid_path), closes(ask_path)
    common = sorted(set(bid).intersection(ask))
    spreads = [ask[timestamp] - bid[timestamp] for timestamp in common]
    spreads = [value for value in spreads if math.isfinite(value) and value > 0]
    if len(spreads) < 100:
        raise ValueError("Fewer than 100 matched positive bid/ask M15 spreads; refusing an unreliable cost estimate")
    return median(spreads), len(spreads)


def main() -> None:
    parser = argparse.ArgumentParser(description="Research-only XAU/USD historical backtest using Dukascopy bid/ask candles.")
    parser.add_argument("--m15-bid", type=Path, required=True)
    parser.add_argument("--m15-ask", type=Path, required=True)
    parser.add_argument("--h1-bid", type=Path, required=True)
    parser.add_argument("--h4-bid", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("backtest-report.json"))
    parser.add_argument("--initial-equity", type=float, default=10000.0)
    parser.add_argument("--risk-percent", type=float, default=0.5)
    parser.add_argument("--slippage-price", type=float, default=0.0)
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    m15 = load_candles(args.m15_bid, "m15", now)
    h1 = load_candles(args.h1_bid, "h1", now)
    h4 = load_candles(args.h4_bid, "h4", now)
    spread, matched_spreads = median_observed_spread(args.m15_bid, args.m15_ask, now)

    result = run_backtest(
        h4,
        h1,
        m15,
        initial_equity=args.initial_equity,
        risk_percent=args.risk_percent,
        spread_price=spread,
        slippage_price=args.slippage_price,
    )
    report = {
        "system": "AURUM Intelligence",
        "instrument": "XAU/USD",
        "mode": "historical research only",
        "data_source": "Dukascopy historical bid/ask feed via dukascopy-node; not Exness or TradingView broker data",
        "data_quality": {
            "m15_bid_completed_bars": len(m15),
            "h1_bid_completed_bars": len(h1),
            "h4_bid_completed_bars": len(h4),
            "m15_first": m15[0]["datetime"],
            "m15_last": m15[-1]["datetime"],
            "matched_m15_bid_ask_closes": matched_spreads,
            "median_observed_m15_spread_price": spread,
            "partial_current_candles_excluded": True,
        },
        "execution_cost_model": {
            "spread": "Constant median of matched historical M15 ask-close minus bid-close; variable spread by time is not modelled",
            "slippage_price_per_side": args.slippage_price,
            "commission_per_unit_round_turn": 0.0,
            "warning": "Slippage and commission are not calibrated to Exness. The median spread is only a proxy, not a broker execution guarantee.",
        },
        "backtest": result,
        "limitations": [
            "Dukascopy prices can differ from Exness and TradingView feeds.",
            "M15 spread uses a constant median, not the actual spread at each entry and exit.",
            "Slippage defaults to zero unless explicitly supplied.",
            "No financing, swap, latency, partial fills, market impact or broker-specific contract sizing is modelled.",
            "A historical result does not establish future profitability; out-of-sample and forward paper testing remain required.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    summary = result.get("summary", {})
    print(json.dumps({
        "status": result.get("status"),
        "bars": report["data_quality"],
        "summary": summary,
        "report": str(args.output),
    }, indent=2))


if __name__ == "__main__":
    main()
