from fastapi import FastAPI

from app.config import settings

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
        "instrument": "XAUUSD",
        "provider_connected": False,
        "data_status": "not_configured",
        "message": "No live market feed is connected. No prices or signals are fabricated.",
    }
