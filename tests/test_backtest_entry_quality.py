from datetime import datetime, timedelta, timezone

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


def test_backtest_skips_entry_when_next_bar_gap_breaks_minimum_reward_risk(monkeypatch):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    h4 = _bars(start - timedelta(hours=120), 40, 240)
    h1 = _bars(start - timedelta(hours=40), 50, 60)
    m15 = _bars(start, 14, 15)
    m15[12].update({"open": 104.0, "high": 104.5, "low": 103.5, "close": 104.1})

    calls = {"count": 0}

    def signal_only_before_gap(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 12:
            return {
                "decision": "BUY",
                "risk": {
                    "stop_loss": 99.0,
                    "take_profit": 105.0,
                    "minimum_reward_to_risk": 2.0,
                },
            }
        return {"decision": "NO TRADE"}

    monkeypatch.setattr(engine, "analyse_top_down", signal_only_before_gap)
    result = engine.run_backtest(h4, h1, m15)

    assert result["summary"]["trades"] == 0
    assert result["summary"]["skipped_unresolved_trades"] == 1
