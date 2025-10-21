"""Smoke tests for the application."""

from fastapi.testclient import TestClient

from src.app.main import app

client = TestClient(app)


def test_health_check():
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "service": "ect-llm-api"}


def test_root_endpoint():
    """Test root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "ECT LLM API is running"
    assert data["version"] == "1.0.0"
    assert "docs" in data
    assert "health" in data


def test_request_id_header():
    """Test that X-Request-Id header is added to responses."""
    response = client.get("/health")
    assert response.status_code == 200
    assert "X-Request-Id" in response.headers
    assert len(response.headers["X-Request-Id"]) > 0


def test_custom_request_id():
    """Test that custom X-Request-Id header is preserved."""
    custom_request_id = "test-request-id-123"
    headers = {"X-Request-Id": custom_request_id}
    response = client.get("/health", headers=headers)
    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == custom_request_id
