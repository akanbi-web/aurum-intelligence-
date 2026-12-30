from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_paper_journal_page_is_served():
    response = client.get("/journal")
    assert response.status_code == 200
    assert "AURUM" in response.text
    assert "localStorage" in response.text
    assert "Export backup" in response.text
