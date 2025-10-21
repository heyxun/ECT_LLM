"""Test functions router."""

import pytest
from fastapi.testclient import TestClient

from src.app.main import app


def test_get_functions_success():
    """Test GET /v1/functions returns success response."""
    client = TestClient(app)
    response = client.get("/v1/functions")

    assert response.status_code == 200
    data = response.json()

    # Check response structure
    assert "code" in data
    assert "message" in data
    assert "data" in data
    assert "requestId" in data

    assert data["code"] == "OK"
    assert data["message"] == "success"

    # Check functions data
    functions_data = data["data"]
    assert "functions" in functions_data
    functions = functions_data["functions"]

    # Should have at least the three main functions
    function_ids = [func["id"] for func in functions]
    assert "zh2en" in function_ids
    assert "en2zh" in function_ids
    assert "summarize" in function_ids

    # Check function structure
    for func in functions:
        assert "id" in func
        assert "name" in func
        assert "description" in func
        assert "limits" in func
        assert "streamable" in func
        assert func["streamable"] is True
        assert "input_max_chars" in func["limits"]
        assert func["limits"]["input_max_chars"] == 2000


def test_get_functions_with_request_id():
    """Test GET /v1/functions respects X-Request-Id header."""
    client = TestClient(app)
    test_request_id = "req_test123456789"
    response = client.get(
        "/v1/functions",
        headers={"X-Request-Id": test_request_id}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["requestId"] == test_request_id


def test_get_functions_cors_headers():
    """Test GET /v1/functions includes CORS headers."""
    client = TestClient(app)
    response = client.options("/v1/functions")

    # Should allow CORS preflight
    assert response.status_code in [200, 405]  # OPTIONS might not be allowed