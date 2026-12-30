from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.config import settings
from app.analysis.top_down import analyse_top_down
from app.backtesting.engine import run_backtest
from app.providers.twelvedata import MarketDataError, TwelveDataProvider

app = FastAPI(
    title=settings.app_name,
    description=(
        "A research-first FX market intelligence service. "
        "Signals are informational and are not financial advice."
    ),
    version=settings.app_version,
)


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "status": "online",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@app.get("/api/v1/market/status", tags=["market"])
def market_status() -> dict[str, str | bool]:
    return {
        "instrument": settings.market_symbol,
        "provider": "Twelve Data",
        "provider_connected": bool(settings.twelve_data_api_key),
        "data_status": (
            "configured_not_yet_verified"
            if settings.twelve_data_api_key
            else "api_key_required"
        ),
        "message": (
            "Provider credentials are configured; request candles to verify access."
            if settings.twelve_data_api_key
            else "Add TWELVE_DATA_API_KEY in Render environment variables."
        ),
    }


@app.get("/api/v1/analysis/top-down", tags=["analysis"])
def top_down_analysis() -> dict:
    """Run the 4H trend -> 1H levels -> 15m confirmation framework."""
    provider = TwelveDataProvider()
    try:
        h4 = provider.get_candles(interval="4h", outputsize=100)["candles"]
        h1 = provider.get_candles(interval="1h", outputsize=100)["candles"]
        m15 = provider.get_candles(interval="15min", outputsize=100)["candles"]
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    result = analyse_top_down(h4, h1, m15)
    return {"symbol": settings.market_symbol, **result}


@app.get("/api/v1/backtest", tags=["backtesting"])
def historical_backtest(
    initial_equity: float = Query(default=10000, gt=0),
    risk_percent: float = Query(default=1.0, gt=0, le=5),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_per_unit: float = Query(default=0.0, ge=0),
) -> dict:
    """Replay the top-down strategy on available historical candles."""
    provider = TwelveDataProvider()
    try:
        h4 = provider.get_candles(interval="4h", outputsize=500)["candles"]
        h1 = provider.get_candles(interval="1h", outputsize=500)["candles"]
        m15 = provider.get_candles(interval="15min", outputsize=500)["candles"]
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    try:
        return {"symbol": settings.market_symbol, **run_backtest(
            h4, h1, m15,
            initial_equity=initial_equity,
            risk_percent=risk_percent,
            spread_price=spread_price,
            slippage_price=slippage_price,
            commission_per_unit=commission_per_unit,
        )}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/market/candles", tags=["market"])
def market_candles(
    interval: str = Query(default="5min", pattern="^(1min|5min|15min|30min|1h|4h|1day)$"),
    outputsize: int = Query(default=100, ge=10, le=500),
) -> dict:
    try:
        return TwelveDataProvider().get_candles(
            interval=interval, outputsize=outputsize
        )
    except MarketDataError as exc:
        status_code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc


@app.get("/dashboard", response_class=HTMLResponse, tags=["analysis"])
def analysis_dashboard() -> HTMLResponse:
    """Serve the live AURUM signal dashboard."""
    page = Path(__file__).parent / "static" / "dashboard.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))


@app.get("/journal", response_class=HTMLResponse, tags=["paper trading"])
def paper_trade_journal() -> HTMLResponse:
    """Serve the browser-local paper trade journal."""
    page = Path(__file__).parent / "static" / "journal.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))
