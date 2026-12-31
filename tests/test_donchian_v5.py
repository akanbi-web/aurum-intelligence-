from datetime import datetime, timedelta, timezone

from app.analysis.donchian_v5 import _adx, _ema, _atr, _session_pass, analyse_donchian, apply_next_m15_entry, closed_candles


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



def test_next_m15_open_sets_exact_entry_stop_and_target():
    h1_start = datetime(2026, 12, 31, 11, 0, tzinfo=timezone.utc)
    h1 = [{"datetime": h1_start.isoformat()}]
    m15_start = h1_start + timedelta(hours=1)
    m15 = [{
        "datetime": m15_start.isoformat(),
        "open": 2500.0,
        "high": 2501.0,
        "low": 2499.0,
        "close": 2500.5,
    }]
    result = {
        "decision": "BUY",
        "risk_template": {"stop_distance": 6.0, "target_distance": 24.0},
    }
    result = apply_next_m15_entry(result, h1, m15, m15_start + timedelta(seconds=20))
    assert result["decision"] == "BUY"
    assert result["risk_template"]["entry"] == 2500.0
    assert result["risk_template"]["stop_loss"] == 2494.0
    assert result["risk_template"]["take_profit"] == 2524.0


def test_next_m15_open_refuses_late_entry():
    h1_start = datetime(2026, 12, 31, 11, 0, tzinfo=timezone.utc)
    h1 = [{"datetime": h1_start.isoformat()}]
    m15_start = h1_start + timedelta(hours=1)
    m15 = [{"datetime": m15_start.isoformat(), "open": 2500.0}]
    result = {"decision": "SELL", "risk_template": {"stop_distance": 6.0, "target_distance": 24.0}}
    result = apply_next_m15_entry(result, h1, m15, m15_start + timedelta(seconds=90))
    assert result["decision"] == "NO TRADE"
    assert result["status"] == "ENTRY_WINDOW_MISSED"


def test_session_window_is_1200_inclusive_and_2100_exclusive():
    from datetime import datetime, timezone

    assert _session_pass(datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc))
    assert _session_pass(datetime(2026, 12, 31, 20, 59, tzinfo=timezone.utc))
    assert not _session_pass(datetime(2026, 12, 31, 21, 0, tzinfo=timezone.utc))
    assert not _session_pass(datetime(2026, 12, 31, 11, 59, tzinfo=timezone.utc))
