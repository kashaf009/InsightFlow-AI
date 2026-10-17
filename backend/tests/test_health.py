from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health_returns_status_and_version() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0"}
