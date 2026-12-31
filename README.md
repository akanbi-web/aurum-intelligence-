# AURUM Intelligence

A research-first Python API for XAU/USD analysis. It is not an automated execution system and does not make profitability claims.

## Current capabilities

- FastAPI health, market status, candle, analysis and backtest endpoints.
- Twelve Data candle adapter with UTC normalization and OHLC/timestamp validation.
- Live analysis excludes unfinished candles and fails closed on insufficient or stale data.
- Top-down 4H structure, 1H levels and 15m confirmation research rules.
- Backtest uses closed candles, next-15m-bar-open entries, conservative stop-first handling when stop and target are both touched, and gap-through exit prices.
- Broker-specification-aware XAU/USD CFD position-size estimate at `/api/v1/risk/position-size`.
- Telegram connection test only; protected by a dedicated admin token; no automatic signal lifecycle or order execution.

## Data feed

Set `TWELVE_DATA_API_KEY` in the Render service environment. A configured key is not proof of a working feed: verify by requesting `/api/v1/market/candles`. Account entitlement, symbol availability, history depth and data delays depend on the Twelve Data plan.

## Position sizing

The sizing endpoint requires account equity, entry, stop and the broker's verified ounces-per-lot contract size. It also accepts lot step, minimum/maximum lot and a USD-to-account-currency conversion rate. It rounds down to the lot step and refuses to round up to a broker minimum if that would exceed the risk budget.

Example (illustrative only; do not assume your broker uses this contract):

```
GET /api/v1/risk/position-size?equity=10000&risk_percent=0.5&entry_price=2400&stop_price=2390&contract_size_oz=100&quote_to_account_rate=1&lot_step=0.01&min_lot=0.01&max_lot=100
```

The endpoint marks broker specifications as unverified. Confirm the exact XAUUSD symbol contract, tick value, lot rules, account currency and conversion with your broker before relying on any output.

## Telegram test endpoint security

Set `AURUM_ADMIN_API_TOKEN` as a secret environment variable in Render before calling `POST /api/v1/telegram/test`. Send it in the `X-Aurum-Admin-Token` header. Do not put the token in a public URL or share it in chat. The endpoint remains disabled until this token is configured.

## Backtesting limitations

The backtest requests up to 5000 candles per timeframe (the provider may return fewer depending on account entitlements). A full 5000-bar 15-minute series spans only about 52 days. That is still not enough to establish edge, robustness, profitability or performance across multiple market regimes. Costs are caller-supplied estimates; variable spreads, market impact, financing, latency, partial fills and full broker execution are not modelled. A longer, clean historical dataset and out-of-sample/walk-forward tests are required before conclusions can be drawn.

## Run and test

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest -q
```

## Safety

Research and paper testing only. No broker orders are placed. No strategy or sizing output should be treated as a guarantee or as a live-trading instruction.
