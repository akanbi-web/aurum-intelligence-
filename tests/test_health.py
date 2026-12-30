from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_market_status_does_not_claim_live_data() -> None:
    response = client.get("/api/v1/market/status")
    assert response.status_code == 200
    assert response.json()["provider_connected"] is False
