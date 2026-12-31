from datetime import datetime, timezone

from app.notifications.signal_dispatch import _claim_signal, _signal_message


def test_signal_claim_prevents_duplicate_delivery(tmp_path):
    db_path = str(tmp_path / "signals.sqlite3")
    assert _claim_signal("same-signal", db_path) is True
    assert _claim_signal("same-signal", db_path) is False
    assert _claim_signal("different-signal", db_path) is True


def test_signal_message_contains_risk_and_paper_only_warning():
    result = {
        "decision": "BUY",
        "strategy": "AURUM V5 H1 Donchian Breakout",
        "risk_template": {
            "entry": 2500.0,
            "stop_loss": 2482.0,
            "take_profit": 2572.0,
            "entry_candle_time": "2026-12-31T12:00:00+00:00",
        },
        "checklist": {
            "h4_trend": {"value": "BULLISH"},
            "h1_adx14": {"value": 28.5},
            "signal_session_utc": {"close_time": "2026-12-31T12:00:00+00:00"},
        },
    }
    message = _signal_message(result, datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc))
    assert "Decision: BUY" in message
    assert "Stop loss: 2482.0" in message
    assert "Take profit: 2572.0" in message
    assert "No order has been placed" in message
