from __future__ import annotations

from typing import Any

import httpx

from app.config import settings


class MarketDataError(RuntimeError):
    pass


class TwelveDataProvider:
    BASE_URL = "https://api.twelvedata.com/time_series"

    def get_candles(
        self, *, interval: str = "5min", outputsize: int = 100
    ) -> dict[str, Any]:
        if not settings.twelve_data_api_key:
            raise MarketDataError("Twelve Data API key is not configured.")

        params = {
            "symbol": settings.market_symbol,
            "interval": interval,
            "outputsize": outputsize,
            "apikey": settings.twelve_data_api_key,
            "format": "JSON",
        }

        try:
            response = httpx.get(self.BASE_URL, params=params, timeout=15.0)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise MarketDataError("Market-data provider request failed.") from exc

        if "values" not in payload:
            # Do not return provider messages verbatim; they may contain request details.
            raise MarketDataError("Provider returned no candle data.")

        candles = []
        for item in reversed(payload["values"]):
            try:
                candles.append({
                    "datetime": item["datetime"],
                    "open": float(item["open"]),
                    "high": float(item["high"]),
                    "low": float(item["low"]),
                    "close": float(item["close"]),
                })
            except (KeyError, TypeError, ValueError) as exc:
                raise MarketDataError("Provider returned malformed candle data.") from exc

        if not candles:
            raise MarketDataError("Provider returned an empty candle series.")

        return {
            "symbol": settings.market_symbol,
            "interval": interval,
            "provider": "Twelve Data",
            "count": len(candles),
            "candles": candles,
        }
