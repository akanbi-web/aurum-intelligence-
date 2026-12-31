# AURUM Intelligence

A research-first Python API for XAU/USD analysis. It is not an automated execution system and does not make profitability claims.

## Current capabilities

- FastAPI health, market status, candle, analysis and backtest endpoints.
- Twelve Data candle adapter with UTC normalization and OHLC/timestamp validation.
- Live analysis excludes unfinished candles and fails closed on insufficient or stale data.
- Top-down 4H structure, 1H levels and 15m confirmation research rules.
- Backtest uses closed candles, next-15m-bar-open entries, conservative stop-first handling when stop and target are both touched, gap-through exit prices, and reports net-of-cost win rate, expectancy, R-multiples, average wins/losses and consecutive win/loss streaks. Target-touch outcome and net trade outcome are reported separately.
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

## Multi-year historical research workflow

The GitHub Actions workflow **AURUM historical XAU/USD research** downloads XAU/USD M15 bid and ask candles plus H1/H4 bid candles from the public Dukascopy feed using `dukascopy-node`, then runs the Python backtest. The default range is 2024-01-01 through 2027-01-01 (end date exclusive; future data is clamped by the downloader). It excludes unfinished current candles and estimates a constant spread from the median of matched M15 ask/bid closes.

The workflow publishes a short-lived artifact containing the JSON report and source CSV files. This is a reproducible reference-data test, not an Exness or TradingView feed test. It does not model time-varying spread, calibrated slippage, commission, financing, latency or broker execution. The downloader is an independent open-source client for Dukascopy's public feed and is not affiliated with or endorsed by Dukascopy. Historical performance is not a guarantee of future results.

## Run and test

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest -q
```

## Safety

Research and paper testing only. No broker orders are placed. No strategy or sizing output should be treated as a guarantee or as a live-trading instruction.
## TradingView paper-signal workflow

A non-executing Pine Script indicator is available at `tradingview/AURUM_XAUUSD_Paper_Signals.pine`.

- Add the script to TradingView Pine Editor and save it as an indicator.
- Use an XAUUSD chart on the 15-minute timeframe. Use the same TradingView data feed consistently during evaluation.
- The script reads the previous completed 4H and 1H EMA values, then checks a 15m pullback/reclaim, RSI momentum and London/New York session filter. Alerts fire only on a confirmed 15m candle close.
- The signal reference entry is the signal candle close. Stop distance is 1.5 ATR by default; target is 2R by default. These are research parameters, not calibrated or proven settings.
- Create a TradingView alert using **Any alert() function call** to receive the JSON message with side, entry, stop and target. TradingView alert delivery and plan limits are controlled by TradingView.
- Place any paper order manually in TradingView Paper Trading. AURUM does not connect to, control or execute TradingView paper orders.
- Record every signal, including NO TRADE periods, missed alerts, spread/slippage assumptions and the actual paper fill. Do not edit settings midway through an evaluation sample without recording a new version.

The Pine indicator is a separate chart-side research implementation, not a verified port of the FastAPI strategy. Its alerts are not a recommendation to trade. Pine compilation, alert delivery and performance must be verified in TradingView before use. No win rate, expectancy or profitability claim is made. The signal's fixed ATR/risk-reward parameters are hypotheses to test, not optimized results.
