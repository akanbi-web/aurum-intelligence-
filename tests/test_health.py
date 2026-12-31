from fastapi.testclient import TestClient

from app.main import app
from app.providers.twelvedata import MarketDataError, TwelveDataProvider

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_market_status_does_not_claim_verified_feed() -> None:
    response = client.get("/api/v1/market/status")
    assert response.status_code == 200
    assert response.json()["provider_connected"] is False
    assert response.json()["data_status"] == "api_key_required"


def test_candles_requires_provider_key() -> None:
    response = client.get("/api/v1/market/candles")
    assert response.status_code == 503


def test_provider_normalizes_candles(monkeypatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {
                "values": [
                    {"datetime": "2026-12-30 02:05:00", "open": "2", "high": "4", "low": "1", "close": "3"},
                    {"datetime": "2026-12-30 02:00:00", "open": "1", "high": "3", "low": "0.5", "close": "2"},
                ]
            }

    monkeypatch.setattr("app.providers.twelvedata.settings.twelve_data_api_key", "test-key")
    monkeypatch.setattr("app.providers.twelvedata.httpx.get", lambda *args, **kwargs: FakeResponse())
    result = TwelveDataProvider().get_candles()
    assert result["count"] == 2
    assert result["candles"][0]["datetime"] == "2026-12-30T02:00:00+00:00"
    assert result["candles"][0]["close"] == 2.0


def test_provider_rejects_provider_error(monkeypatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {"status": "error", "message": "invalid key"}

    monkeypatch.setattr("app.providers.twelvedata.settings.twelve_data_api_key", "test-key")
    monkeypatch.setattr("app.providers.twelvedata.httpx.get", lambda *args, **kwargs: FakeResponse())
    try:
        TwelveDataProvider().get_candles()
        assert False, "Expected MarketDataError"
    except MarketDataError:
        pass


def test_provider_rejects_invalid_ohlc(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "values": [
                    {"datetime": "2026-12-30 02:05:00", "open": "2", "high": "1", "low": "0.5", "close": "3"}
                ]
            }

    monkeypatch.setattr("app.providers.twelvedata.settings.twelve_data_api_key", "test-key")
    monkeypatch.setattr("app.providers.twelvedata.httpx.get", lambda *args, **kwargs: FakeResponse())
    try:
        TwelveDataProvider().get_candles()
        assert False, "Expected MarketDataError for invalid OHLC"
    except MarketDataError:
        pass


def test_position_size_endpoint_returns_estimate_and_unverified_flag():
    response = client.get(
        "/api/v1/risk/position-size",
        params={
            "equity": 10000,
            "risk_percent": 0.5,
            "entry_price": 2400,
            "stop_price": 2390,
            "contract_size_oz": 100,
            "quote_to_account_rate": 1,
            "lot_step": 0.01,
            "min_lot": 0.01,
            "max_lot": 100,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["broker_specifications_verified"] is False
    assert payload["trade_allowed_by_size"] is True
    assert payload["lots"] == 0.05
    assert payload["estimated_loss_at_stop_account_currency"] == 500


def test_position_size_endpoint_rejects_invalid_broker_constraints():
    response = client.get(
        "/api/v1/risk/position-size",
        params={
            "equity": 10000,
            "entry_price": 2400,
            "stop_price": 2390,
            "contract_size_oz": 100,
            "lot_step": 0.1,
            "min_lot": 0.1,
            "max_lot": 0.05,
        },
    )
    assert response.status_code == 422



def test_telegram_test_endpoint_requires_admin_token(monkeypatch):
    monkeypatch.setattr("app.main.settings.aurum_admin_api_token", "test-admin-token")
    response = client.post("/api/v1/telegram/test")
    assert response.status_code == 403


def test_telegram_test_endpoint_is_disabled_without_admin_token(monkeypatch):
    monkeypatch.setattr("app.main.settings.aurum_admin_api_token", "")
    response = client.post("/api/v1/telegram/test")
    assert response.status_code == 503
