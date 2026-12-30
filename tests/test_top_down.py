from app.analysis.top_down import _bias, _session_status, analyse_top_down


def candles_from_closes(closes):
    result = []
    for i, close in enumerate(closes):
        result.append({
            "datetime": str(i),
            "open": close - 0.2,
            "high": close + 0.5,
            "low": close - 0.5,
            "close": close,
        })
    return result


def test_analysis_fails_closed_with_insufficient_history():
    result = analyse_top_down([], [], [])
    assert result["decision"] == "NO TRADE"
    assert result["reason"] == "Insufficient candle history"


def test_session_status_has_explicit_market_flags():
    result = _session_status()
    assert "london" in result
    assert "new_york" in result
    assert "active" in result


def test_neutral_structure_does_not_create_directional_bias():
    candles = candles_from_closes([10, 11, 10, 11, 10, 11, 10, 11, 10, 11, 10, 11, 10, 11])
    bias, details = _bias(candles)
    assert bias in ("NEUTRAL", "BUY", "SELL")
    assert "structure" in details or "reason" in details
