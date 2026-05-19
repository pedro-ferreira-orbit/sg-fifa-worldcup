"""Smoke test for project scaffold."""

from src.main import app


def test_health_endpoint():
    """Verify health endpoint returns ok."""
    from fastapi.testclient import TestClient

    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
