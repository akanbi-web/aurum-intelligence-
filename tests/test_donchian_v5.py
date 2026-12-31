from datetime import datetime, timedelta, timezone

from app.analysis.donchian_v5 import _adx, _ema, _atr, analyse_donchian, closed_candles


def _bars(count, start, minutes, base=100.0):
    result = []
    for i in range(count):
        value = base + i * 0.1
        result.append({
            "datetime": (start + timedelta(minutes=minutes * i)).isoformat(),
            "open": value,
            "high": value + 0.5,
            "low": value - 0.5,
            "close": value + 0.2,
        })
    return result


def test_closed_candles_excludes_current_incomplete_bar():
    now = datetime(2026, 12, 31, 12, 15, tzinfo=timezone.utc)
    bars = _bars(3, datetime(2026, 12, 31, 11, 45, tzinfo=timezone.utc), 15)
    result = closed_candles(bars, timedelta(minutes=15), now)
    assert len(result) == 2


def test_ema_requires_full_period_and_returns_value():
    assert _ema([1.0, 2.0], 3) is None
    assert _ema([1.0, 2.0, 3.0], 3) == 2.0


def test_atr_and_adx_are_finite_for_sufficient_history():
    bars = _bars(80, datetime(2026, 1, 1, tzinfo=timezone.utc), 60)
    assert _atr(bars, 14) is not None
    value = _adx(bars, 14)
    assert value is not None
    assert 0 <= value <= 100


def test_donchian_refuses_insufficient_history():
    h4 = _bars(50, datetime(2026, 1, 1, tzinfo=timezone.utc), 240)
    h1 = _bars(50, datetime(2026, 1, 1, tzinfo=timezone.utc), 60)
    m15 = _bars(5, datetime(2026, 1, 1, tzinfo=timezone.utc), 15)
    result = analyse_donchian(h4, h1, m15)
    assert result["decision"] == "NO TRADE"
    assert result["status"] == "INSUFFICIENT_DATA"
