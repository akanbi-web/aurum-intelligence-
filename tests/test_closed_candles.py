from datetime import datetime, timezone

from app.main import _closed_candles


def test_live_analysis_excludes_unfinished_candles():
    candles = [
        {"datetime": "2026-12-31T12:00:00+00:00", "open": 1, "high": 2, "low": 0, "close": 1},
        {"datetime": "2026-12-31T12:15:00+00:00", "open": 1, "high": 2, "low": 0, "close": 1},
    ]
    now = datetime(2026, 12, 31, 12, 20, tzinfo=timezone.utc)
    closed = _closed_candles(candles, "15min", now)
    assert [c["datetime"] for c in closed] == ["2026-12-31T12:00:00+00:00"]
