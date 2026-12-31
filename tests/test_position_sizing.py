import pytest

from app.risk.position_sizing import calculate_xauusd_position_size


def test_position_size_uses_contract_size_and_rounds_down_to_lot_step():
    result = calculate_xauusd_position_size(
        equity=10_000,
        risk_percent=1,
        entry_price=2_400,
        stop_price=2_390,
        contract_size_oz=100,
        lot_step=0.01,
        min_lot=0.01,
        max_lot=100,
    )
    # $100 risk / ($10 move * 100 oz per lot) = 0.10 lots.
    assert result["trade_allowed_by_size"] is True
    assert result["lots"] == 0.1
    assert result["estimated_loss_at_stop_account_currency"] == 100


def test_position_size_refuses_to_round_up_to_broker_minimum():
    result = calculate_xauusd_position_size(
        equity=100,
        risk_percent=0.5,
        entry_price=2_400,
        stop_price=2_390,
        contract_size_oz=100,
        lot_step=0.01,
        min_lot=0.01,
    )
    assert result["trade_allowed_by_size"] is False
    assert result["lots"] == 0


def test_position_size_converts_quote_currency_to_account_currency():
    result = calculate_xauusd_position_size(
        equity=10_000,
        risk_percent=1,
        entry_price=2_400,
        stop_price=2_390,
        contract_size_oz=100,
        quote_to_account_rate=1500,
        lot_step=0.01,
        min_lot=0.01,
    )
    assert result["lots"] == 0.0
    assert result["trade_allowed_by_size"] is False


@pytest.mark.parametrize("overrides", [
    {"equity": 0},
    {"risk_percent": 0},
    {"risk_percent": 5.1},
    {"entry_price": 0},
    {"stop_price": 2400},
    {"contract_size_oz": 0},
    {"lot_step": 0},
    {"min_lot": 0},
    {"max_lot": 0.001},
])
def test_position_size_rejects_invalid_inputs(overrides):
    values = {
        "equity": 10_000,
        "risk_percent": 1,
        "entry_price": 2_400,
        "stop_price": 2_390,
        "contract_size_oz": 100,
    }
    values.update(overrides)
    with pytest.raises(ValueError):
        calculate_xauusd_position_size(**values)
