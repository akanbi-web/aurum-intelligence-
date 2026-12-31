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
            "timezone": "UTC",
        }

        try:
            response = httpx.get(self.BASE_URL, params=params, timeout=20.0)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            # Never include the request URL: it contains the API key.
            raise MarketDataError(
                f"Twelve Data returned HTTP {exc.response.status_code}."
            ) from exc
        except httpx.TimeoutException as exc:
            raise MarketDataError("Twelve Data connection timed out.") from exc
        except httpx.RequestError as exc:
            raise MarketDataError(
                f"Could not connect to Twelve Data ({type(exc).__name__})."
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise MarketDataError("Twelve Data returned an unreadable response.") from exc

        if not isinstance(payload, dict) or "values" not in payload:
            # Do not return provider messages verbatim; keep diagnostics secret-safe.
            provider_code = payload.get("code") if isinstance(payload, dict) else None
            if provider_code is not None:
                raise MarketDataError(
                    f"Twelve Data returned an API error (code {provider_code}). "
                    "Check the symbol and your account's API access."
                )
            raise MarketDataError("Twelve Data returned no candle data.")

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
