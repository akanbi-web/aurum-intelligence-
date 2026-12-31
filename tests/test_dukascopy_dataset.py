import csv
from datetime import datetime, timedelta, timezone

import pytest

from scripts.run_dukascopy_backtest import load_candles, median_observed_spread


def _write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "open", "high", "low", "close"])
        writer.writeheader()
        writer.writerows(rows)


def test_loader_excludes_unfinished_current_candle(tmp_path):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows = []
    for index in range(2):
        timestamp = start + timedelta(minutes=index * 15)
        rows.append({
            "timestamp": int(timestamp.timestamp() * 1000),
            "open": 100,
            "high": 101,
            "low": 99,
            "close": 100.5,
        })
    path = tmp_path / "m15.csv"
    _write_csv(path, rows)

    candles = load_candles(path, "m15", start + timedelta(minutes=20))

    assert len(candles) == 1
    assert candles[0]["datetime"] == start.isoformat()


def test_spread_estimator_uses_matched_completed_bid_ask_closes(tmp_path):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    bid_rows = []
    ask_rows = []
    for index in range(101):
        timestamp = start + timedelta(minutes=index * 15)
        base = 2600.0 + index / 100
        common = {
            "timestamp": int(timestamp.timestamp() * 1000),
            "open": base,
            "high": base + 1,
            "low": base - 1,
            "close": base,
        }
        bid_rows.append(common)
        ask_rows.append({**common, "open": base + 0.2, "high": base + 1.2, "low": base - 0.8, "close": base + 0.2})

    bid_path = tmp_path / "bid.csv"
    ask_path = tmp_path / "ask.csv"
    _write_csv(bid_path, bid_rows)
    _write_csv(ask_path, ask_rows)

    spread, count = median_observed_spread(
        bid_path, ask_path, start + timedelta(minutes=101 * 15)
    )

    assert count == 101
    assert spread == pytest.approx(0.2)


def test_spread_estimator_refuses_too_few_matched_rows(tmp_path):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows = [{
        "timestamp": int((start + timedelta(minutes=i * 15)).timestamp() * 1000),
        "open": 100,
        "high": 101,
        "low": 99,
        "close": 100,
    } for i in range(10)]
    bid_path = tmp_path / "bid.csv"
    ask_path = tmp_path / "ask.csv"
    _write_csv(bid_path, rows)
    _write_csv(ask_path, [{**row, "close": 100.2} for row in rows])

    with pytest.raises(ValueError, match="Fewer than 100"):
        median_observed_spread(bid_path, ask_path, start + timedelta(days=1))
