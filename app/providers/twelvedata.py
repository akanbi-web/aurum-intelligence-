from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import settings


class MarketDataError(RuntimeError):
    pass


INTERVAL_SECONDS = {
    "1min": 60, "5min": 300, "15min": 900, "30min": 1800,
    "1h": 3600, "4h": 14400, "1day": 86400,
}


def parse_candle_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise MarketDataError("Provider returned an invalid candle timestamp.") from exc
    if parsed.tzinfo is None:
        # Requests explicitly ask Twelve Data for UTC timestamps.
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class TwelveDataProvider:
    BASE_URL = "https://api.twelvedata.com/time_series"

    def get_candles(
        self, *, interval: str = "5min", outputsize: int = 100
    ) -> dict[str, Any]:
        if not settings.twelve_data_api_key:
            raise MarketDataError("Twelve Data API key is not configured.")
        if interval not in INTERVAL_SECONDS:
            raise MarketDataError("Unsupported candle interval.")
        if not 10 <= outputsize <= 5000:
            raise MarketDataError("Candle outputsize must be between 10 and 5000.")

        params = {
            "symbol": settings.market_symbol,
            "interval": interval,
            "outputsize": outputsize,
            "timezone": "UTC",
            "apikey": settings.twelve_data_api_key,
            "format": "JSON",
        }

        try:
            response = httpx.get(self.BASE_URL, params=params, timeout=20.0)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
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

        if not isinstance(payload, dict) or not isinstance(payload.get("values"), list):
            provider_code = payload.get("code") if isinstance(payload, dict) else None
            if provider_code is not None:
                raise MarketDataError(
                    f"Twelve Data returned an API error (code {provider_code}). "
                    "Check the symbol and your account's API access."
                )
            raise MarketDataError("Twelve Data returned no candle data.")

        candles: list[dict[str, Any]] = []
        seen: set[datetime] = set()
        for item in reversed(payload["values"]):
            try:
                timestamp = parse_candle_time(item["datetime"])
                values = {key: float(item[key]) for key in ("open", "high", "low", "close")}
            except (KeyError, TypeError, ValueError) as exc:
                raise MarketDataError("Provider returned malformed candle data.") from exc

            if not all(math.isfinite(value) for value in values.values()):
                raise MarketDataError("Provider returned non-finite OHLC values.")
            if values["high"] < max(values["open"], values["close"], values["low"]):
                raise MarketDataError("Provider returned an invalid candle high.")
            if values["low"] > min(values["open"], values["close"], values["high"]):
                raise MarketDataError("Provider returned an invalid candle low.")
            if timestamp in seen:
                raise MarketDataError("Provider returned duplicate candle timestamps.")
            seen.add(timestamp)
            candles.append({
                "datetime": timestamp.isoformat(),
                **values,
            })

        if not candles:
            raise MarketDataError("Provider returned an empty candle series.")
        if any(
            parse_candle_time(candles[i]["datetime"]) >= parse_candle_time(candles[i + 1]["datetime"])
            for i in range(len(candles) - 1)
        ):
            raise MarketDataError("Provider candle timestamps are not strictly ascending.")

        return {
            "symbol": settings.market_symbol,
            "interval": interval,
            "provider": "Twelve Data",
            "count": len(candles),
            "candles": candles,
        }
