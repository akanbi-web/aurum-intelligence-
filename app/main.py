from pathlib import Path
import hmac
from datetime import datetime, timedelta, timezone
from time import monotonic

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.config import settings
from app.analysis.top_down import analyse_top_down
from app.backtesting.engine import run_backtest
from app.risk.position_sizing import calculate_xauusd_position_size
from app.providers.twelvedata import (
    INTERVAL_SECONDS, MarketDataError, TwelveDataProvider, parse_candle_time,
)
from app.notifications.telegram import (
    TelegramNotificationError,
    send_telegram_message,
    telegram_is_configured,
)

app = FastAPI(
    title=settings.app_name,
    description=(
        "A research-first FX market intelligence service. "
        "Signals are informational and are not financial advice."
    ),
    version=settings.app_version,
)


def _closed_candles(candles: list[dict], interval: str, now: datetime) -> list[dict]:
    duration = timedelta(seconds=INTERVAL_SECONDS[interval])
    return [
        candle for candle in candles
        if parse_candle_time(str(candle["datetime"])) + duration <= now
    ]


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
    configured = bool(settings.twelve_data_api_key)
    return {
        "instrument": settings.market_symbol,
        "provider": "Twelve Data",
        "credentials_configured": configured,
        "provider_connected": False,
        "data_status": "configured_not_yet_verified" if configured else "api_key_required",
        "message": (
            "Credentials are present; a successful candle request is still required to verify the feed."
            if configured else
            "Add TWELVE_DATA_API_KEY in Render environment variables."
        ),
    }


@app.get("/api/v1/analysis/top-down", tags=["analysis"])
def top_down_analysis() -> dict:
    """Analyse only completed 4H, 1H and 15m candles."""
    provider = TwelveDataProvider()
    try:
        h4_raw = provider.get_candles(interval="4h", outputsize=100)["candles"]
        h1_raw = provider.get_candles(interval="1h", outputsize=100)["candles"]
        m15_raw = provider.get_candles(interval="15min", outputsize=100)["candles"]
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    h4 = _closed_candles(h4_raw, "4h", now)
    h1 = _closed_candles(h1_raw, "1h", now)
    m15 = _closed_candles(m15_raw, "15min", now)
    if min(len(h4), len(h1), len(m15)) < 12:
        return {
            "symbol": settings.market_symbol,
            "decision": "NO TRADE",
            "reasons": ["Insufficient completed candle history after excluding live candles."],
            "data_quality": {
                "status": "insufficient_closed_candles",
                "closed_counts": {"4h": len(h4), "1h": len(h1), "15min": len(m15)},
                "partial_candles_excluded": True,
            },
        }

    latest_m15 = parse_candle_time(str(m15[-1]["datetime"]))
    age_seconds = (now - (latest_m15 + timedelta(minutes=15))).total_seconds()
    if age_seconds < -300:
        return {
            "symbol": settings.market_symbol,
            "decision": "NO TRADE",
            "reasons": ["Provider candle timestamp is unexpectedly in the future."],
            "data_quality": {"status": "invalid_future_timestamp"},
        }
    if age_seconds > 30 * 60:
        return {
            "symbol": settings.market_symbol,
            "decision": "NO TRADE",
            "reasons": ["Latest completed 15m candle is stale; waiting for fresh market data."],
            "data_quality": {
                "status": "stale",
                "last_completed_15m_candle": latest_m15.isoformat(),
                "age_minutes": round(age_seconds / 60, 1),
                "partial_candles_excluded": True,
            },
        }

    result = analyse_top_down(h4, h1, m15, now=now)
    result["data_quality"] = {
        "status": "fresh",
        "closed_counts": {"4h": len(h4), "1h": len(h1), "15min": len(m15)},
        "last_completed_15m_candle": latest_m15.isoformat(),
        "age_minutes": round(max(0, age_seconds) / 60, 1),
        "partial_candles_excluded": True,
        "provider": "Twelve Data",
    }
    return {"symbol": settings.market_symbol, **result}


@app.get("/api/v1/risk/position-size", tags=["risk management"])
def position_size(
    equity: float = Query(..., gt=0, description="Account equity in account currency"),
    risk_percent: float = Query(default=0.5, gt=0, le=5),
    entry_price: float = Query(..., gt=0),
    stop_price: float = Query(..., gt=0),
    contract_size_oz: float = Query(..., gt=0, description="Verified ounces per 1.00 broker lot"),
    quote_to_account_rate: float = Query(default=1.0, gt=0, description="USD-to-account-currency conversion; use 1 for USD account"),
    lot_step: float = Query(default=0.01, gt=0),
    min_lot: float = Query(default=0.01, gt=0),
    max_lot: float = Query(default=100.0, gt=0),
) -> dict:
    """Estimate broker lots from explicitly supplied broker contract specifications."""
    try:
        result = calculate_xauusd_position_size(
            equity=equity,
            risk_percent=risk_percent,
            entry_price=entry_price,
            stop_price=stop_price,
            contract_size_oz=contract_size_oz,
            quote_to_account_rate=quote_to_account_rate,
            lot_step=lot_step,
            min_lot=min_lot,
            max_lot=max_lot,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "symbol": "XAU/USD",
        "model": "Linear USD-quoted CFD estimate",
        "broker_specifications_verified": False,
        **result,
    }


@app.get("/api/v1/backtest", tags=["backtesting"])
def historical_backtest(
    initial_equity: float = Query(default=10000, gt=0),
    risk_percent: float = Query(default=1.0, gt=0, le=5),
    spread_price: float = Query(default=0.0, ge=0),
    slippage_price: float = Query(default=0.0, ge=0),
    commission_per_unit: float = Query(default=0.0, ge=0),
    history_bars: int = Query(default=5000, ge=500, le=5000),
) -> dict:
    """Replay the top-down strategy on the largest supported historical candle window."""
    provider = TwelveDataProvider()
    try:
        h4 = provider.get_candles(interval="4h", outputsize=history_bars)["candles"]
        h1 = provider.get_candles(interval="1h", outputsize=history_bars)["candles"]
        m15 = provider.get_candles(interval="15min", outputsize=history_bars)["candles"]
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    try:
        result = run_backtest(
            h4, h1, m15,
            initial_equity=initial_equity,
            risk_percent=risk_percent,
            spread_price=spread_price,
            slippage_price=slippage_price,
            commission_per_unit=commission_per_unit,
        )
        result["data_limitations"] = (
            "Requested up to 5000 candles per timeframe; the provider may return fewer based on plan entitlements. "
            "Even a full 5000-bar 15m window is only about 52 days and is not multi-regime or walk-forward validation."
        )
        return {"symbol": settings.market_symbol, **result}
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
    page = Path(__file__).parent / "static" / "dashboard.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))


@app.get("/journal", response_class=HTMLResponse, tags=["paper trading"])
def paper_trade_journal() -> HTMLResponse:
    page = Path(__file__).parent / "static" / "journal.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))


_telegram_last_test_at = 0.0


@app.get("/api/v1/telegram/status", tags=["notifications"])
def telegram_status() -> dict[str, bool | str]:
    configured = telegram_is_configured()
    return {
        "configured": configured,
        "message": "Telegram credentials are configured." if configured else
        "Add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in Render to connect your bot.",
    }


@app.post("/api/v1/telegram/test", tags=["notifications"])
def telegram_test_message(
    admin_token: str = Header(default="", alias="X-Aurum-Admin-Token"),
) -> dict[str, str]:
    """Send one fixed test message to the configured Telegram chat."""
    global _telegram_last_test_at
    if not settings.aurum_admin_api_token:
        raise HTTPException(status_code=503, detail="Set AURUM_ADMIN_API_TOKEN in Render before using this endpoint.")
    if not hmac.compare_digest(admin_token, settings.aurum_admin_api_token):
        raise HTTPException(status_code=403, detail="Invalid admin token.")
    if not telegram_is_configured():
        raise HTTPException(
            status_code=503,
            detail="Telegram is not configured. Add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in Render.",
        )
    now = monotonic()
    if now - _telegram_last_test_at < 60:
        raise HTTPException(
            status_code=429,
            detail="A test message was sent recently. Wait 60 seconds before trying again.",
        )
    message = (
        "🟡 AURUM INTELLIGENCE — CONNECTION TEST\n\n"
        "Your Telegram bot is connected successfully.\n"
        "This is only a setup test, not a trading signal.\n\n"
        f"Time: {datetime.now(timezone.utc).isoformat()}"
    )
    try:
        send_telegram_message(message)
    except TelegramNotificationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    _telegram_last_test_at = now
    return {"status": "sent", "message": "AURUM test message sent to Telegram."}
