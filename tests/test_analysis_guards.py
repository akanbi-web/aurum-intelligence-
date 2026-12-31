from app.analysis.top_down import _valid_trade_levels


def test_buy_requires_stop_below_price_and_target_above_price():
    assert _valid_trade_levels("BUY", 2350.0, 2340.0, 2370.0)
    assert not _valid_trade_levels("BUY", 2350.0, 2360.0, 2370.0)
    assert not _valid_trade_levels("BUY", 2350.0, 2340.0, 2345.0)


def test_sell_requires_target_below_price_and_stop_above_price():
    assert _valid_trade_levels("SELL", 2350.0, 2360.0, 2330.0)
    assert not _valid_trade_levels("SELL", 2350.0, 2340.0, 2330.0)
    assert not _valid_trade_levels("SELL", 2350.0, 2360.0, 2355.0)


def test_trade_levels_reject_missing_or_unknown_direction():
    assert not _valid_trade_levels("BUY", 2350.0, None, 2370.0)
    assert not _valid_trade_levels("SELL", 2350.0, 2360.0, None)
    assert not _valid_trade_levels("HOLD", 2350.0, 2340.0, 2370.0)
