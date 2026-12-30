from datetime import datetime, timedelta, timezone

import pytest

from app.backtesting.engine import run_backtest


def _candles(count, interval_minutes):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(count):
        price = 100 + (i % 7) * 0.1
        rows.append({
            "datetime": (start + timedelta(minutes=i * interval_minutes)).isoformat(),
            "open": price,
            "high": price + 0.2,
            "low": price - 0.2,
            "close": price + 0.05,
        })
    return rows


def test_backtest_returns_safe_empty_result_when_no_setup_exists():
    result = run_backtest(
        _candles(30, 240),
        _candles(60, 60),
        _candles(80, 15),
    )
    assert result["status"] == "insufficient_trades"
    assert result["summary"]["trades"] == 0
    assert result["summary"]["ending_equity"] == 10000


def test_backtest_rejects_invalid_risk():
    with pytest.raises(ValueError):
        run_backtest([], [], [], risk_percent=10)


def test_backtest_exposes_cost_and_data_limitations():
    result = run_backtest([], [], [])
    assert "cost_model" in result["assumptions"]
    assert result["summary"]["estimated_total_costs"] == 0
    assert "warning" in result


def test_backtest_rejects_negative_cost_inputs():
    with pytest.raises(ValueError):
        run_backtest([], [], [], spread_price=-0.1)
