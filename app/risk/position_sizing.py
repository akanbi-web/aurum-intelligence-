from __future__ import annotations

import math


def calculate_xauusd_position_size(
    *,
    equity: float,
    risk_percent: float,
    entry_price: float,
    stop_price: float,
    contract_size_oz: float,
    quote_to_account_rate: float = 1.0,
    lot_step: float = 0.01,
    min_lot: float = 0.01,
    max_lot: float = 100.0,
) -> dict[str, float | bool | str]:
    """Estimate XAU/USD CFD lots for a linear USD-quoted contract.

    contract_size_oz is ounces per 1.00 lot. quote_to_account_rate converts
    one USD of quote P&L into one unit of the account currency. All broker
    inputs must be verified against the exact symbol specification.
    """
    values = {
        "equity": equity,
        "risk_percent": risk_percent,
        "entry_price": entry_price,
        "stop_price": stop_price,
        "contract_size_oz": contract_size_oz,
        "quote_to_account_rate": quote_to_account_rate,
        "lot_step": lot_step,
        "min_lot": min_lot,
        "max_lot": max_lot,
    }
    if not all(math.isfinite(float(v)) for v in values.values()):
        raise ValueError("All sizing inputs must be finite numbers.")
    if equity <= 0 or not 0 < risk_percent <= 5:
        raise ValueError("Equity must be positive and risk_percent must be above 0 and at most 5.")
    if entry_price <= 0 or stop_price <= 0 or entry_price == stop_price:
        raise ValueError("Entry and stop must be positive and different.")
    if contract_size_oz <= 0 or quote_to_account_rate <= 0:
        raise ValueError("Contract size and quote-to-account conversion rate must be positive.")
    if lot_step <= 0 or min_lot <= 0 or max_lot < min_lot:
        raise ValueError("Lot step and minimum lot must be positive; maximum lot must be at least minimum lot.")

    max_step_aligned = math.floor((max_lot + 1e-12) / lot_step) * lot_step
    if max_step_aligned < min_lot:
        raise ValueError("Broker maximum lot cannot reach the minimum lot using the supplied lot step.")

    risk_cash = equity * risk_percent / 100.0
    stop_distance = abs(entry_price - stop_price)
    loss_per_lot = stop_distance * contract_size_oz * quote_to_account_rate
    raw_lots = risk_cash / loss_per_lot
    stepped_lots = math.floor((raw_lots + 1e-12) / lot_step) * lot_step
    lots = round(min(stepped_lots, max_step_aligned), 8)
    actual_risk = lots * loss_per_lot

    if lots < min_lot:
        return {
            "trade_allowed_by_size": False,
            "lots": 0.0,
            "raw_lots": round(raw_lots, 8),
            "risk_budget_account_currency": round(risk_cash, 2),
            "estimated_loss_at_stop_account_currency": 0.0,
            "loss_per_lot_account_currency": round(loss_per_lot, 4),
            "reason": "Calculated size is below the broker minimum lot. Do not round up; reduce risk or skip the trade.",
        }

    return {
        "trade_allowed_by_size": True,
        "lots": lots,
        "raw_lots": round(raw_lots, 8),
        "units_oz": round(lots * contract_size_oz, 4),
        "risk_budget_account_currency": round(risk_cash, 2),
        "estimated_loss_at_stop_account_currency": round(actual_risk, 2),
        "loss_per_lot_account_currency": round(loss_per_lot, 4),
        "reason": "Estimate only; verify broker contract size, lot step, minimum, maximum and account-currency conversion.",
    }
