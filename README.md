# AURUM Intelligence

A research-first Python API foundation for foreign-exchange market analysis, starting with XAUUSD.

## Current status

- FastAPI service with health and market-status endpoints.
- Automated tests for service health and truthful market-feed status.
- No live market-data provider is connected yet.
- No prices, trading signals, or profitability claims are fabricated.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `/docs` for the API documentation and `/health` for the health check.

## Test

```bash
pytest
```

## Deploy

The included `render.yaml` defines a small Python web service. Connect this repository to Render and deploy the Blueprint. The service health check uses `/health`.

## Safety

This project is an analysis foundation, not an automated trading bot. Market-data quality, strategy validation, backtesting, and risk controls must be implemented and tested before any live trading use.
