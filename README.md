# AURUM Intelligence

A research-first Python API foundation for foreign-exchange market analysis, starting with XAU/USD (gold).

## Current capabilities

- FastAPI service with health and market-status endpoints.
- Twelve Data candle-data adapter for XAU/USD.
- Candle endpoint: `GET /api/v1/market/candles?interval=5min&outputsize=100`.
- Supported intervals: 1min, 5min, 15min, 30min, 1h, 4h, 1day.
- Provider credentials are read from the `TWELVE_DATA_API_KEY` environment variable.
- No live feed is claimed until an authenticated candle request succeeds.
- No trading signals or profitability claims are generated.

## Configure the data feed

1. Create a Twelve Data account and obtain an API key.
2. In Render, open the AURUM service, then Environment.
3. Add `TWELVE_DATA_API_KEY` with your key as its value.
4. Save changes and allow Render to deploy.
5. Check `/api/v1/market/status`, then request `/api/v1/market/candles`.

The free Basic plan currently advertises 8 API credits per minute and 800 per day. Gold/XAU access and the exact symbol entitlement must be confirmed by a successful request on the account. Basic data is for personal/internal use, not commercial redistribution.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Test

```bash
pytest
```

## Safety

This project is an analysis foundation, not an automated trading bot. Validate feed quality, timestamps, spreads, strategy performance, out-of-sample results, and risk controls before considering any live trading.
