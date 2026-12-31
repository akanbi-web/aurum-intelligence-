from datetime import datetime, timedelta, timezone

import pytest

from app.backtesting import engine


def _bars(start, count, minutes, *, open_price=100.0, high=100.5, low=99.5, close=100.0):
    return [
        {
            "datetime": (start + timedelta(minutes=i * minutes)).isoformat(),
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
        }
        for i in range(count)
    ]


def test_backtest_enters_at_next_bar_open_not_signal_close(monkeypatch):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    h4 = _bars(start - timedelta(hours=120), 40, 240)
    h1 = _bars(start - timedelta(hours=40), 50, 60)
    m15 = _bars(start, 14, 15)
    m15[11]["close"] = 100.0
    m15[12].update({"open": 102.0, "high": 109.0, "low": 101.0, "close": 105.0})

    monkeypatch.setattr(engine, "analyse_top_down", lambda *args, **kwargs: {
        "decision": "BUY",
        "risk": {"stop_loss": 99.0, "take_profit": 108.0, "minimum_reward_to_risk": 1.0},
    })
    result = engine.run_backtest(h4, h1, m15)
    assert result["summary"]["trades"] == 1
    trade = result["trades"][0]
    assert trade["entry"] == 102.0
    assert trade["entry_time"] == m15[12]["datetime"]
    assert trade["outcome"] == "WIN"
    assert trade["risk_cash_at_entry"] == 100.0
    assert trade["r_multiple_after_costs"] == 2.0
    assert result["summary"]["expectancy_per_trade"] == 200.0
    assert result["summary"]["average_r_multiple_after_costs"] == 2.0
    assert result["summary"]["max_consecutive_wins"] == 1


def test_backtest_applies_gap_through_stop_at_observed_open(monkeypatch):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    h4 = _bars(start - timedelta(hours=120), 40, 240)
    h1 = _bars(start - timedelta(hours=40), 50, 60)
    m15 = _bars(start, 14, 15)
    m15[12].update({"open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0})
    m15[13].update({"open": 98.0, "high": 99.0, "low": 97.0, "close": 98.5})

    monkeypatch.setattr(engine, "analyse_top_down", lambda *args, **kwargs: {
        "decision": "BUY",
        "risk": {"stop_loss": 99.0, "take_profit": 105.0},
    })
    result = engine.run_backtest(h4, h1, m15)
    assert result["summary"]["trades"] == 1
    assert result["trades"][0]["exit"] == 98.0
    assert result["trades"][0]["outcome"] == "LOSS_GAP"


@pytest.mark.parametrize("kwargs", [
    {"initial_equity": float("inf")},
    {"spread_price": float("nan")},
    {"slippage_price": float("inf")},
    {"commission_per_unit": float("nan")},
])
def test_backtest_rejects_non_finite_assumptions(kwargs):
    with pytest.raises(ValueError, match="finite"):
        engine.run_backtest([], [], [], **kwargs)


def test_win_rate_uses_net_profit_after_costs_not_target_touch(monkeypatch):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    h4 = _bars(start - timedelta(hours=120), 40, 240)
    h1 = _bars(start - timedelta(hours=40), 50, 60)
    m15 = _bars(start, 14, 15)
    m15[12].update({"open": 100.0, "high": 102.1, "low": 99.8, "close": 102.0})

    calls = {"count": 0}

    def one_buy_signal(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return {
                "decision": "BUY",
                "risk": {
                    "stop_loss": 99.0,
                    "take_profit": 102.0,
                    "minimum_reward_to_risk": 2.0,
                },
            }
        return {"decision": "NO TRADE"}

    monkeypatch.setattr(engine, "analyse_top_down", one_buy_signal)
    result = engine.run_backtest(h4, h1, m15, spread_price=3.0)

    assert result["trades"][0]["outcome"] == "WIN"
    assert result["trades"][0]["net_outcome"] == "LOSS"
    assert result["trades"][0]["pnl"] == -100.0
    assert result["summary"]["wins"] == 0
    assert result["summary"]["losses"] == 1
    assert result["summary"]["win_rate_percent"] == 0.0
