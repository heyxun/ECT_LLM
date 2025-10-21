"""Test tasks router."""

import pytest
from fastapi.testclient import TestClient

from src.app.utils.ids import generate_task_id


def test_submit_task_success_zh2en(client_with_task_manager):
    """Test successful zh2en task submission."""
    client = client_with_task_manager
    task_id = generate_task_id()
    payload = {
        "input": "你好世界，这是一个测试。"
    }

    response = client.post(
        f"/v1/tasks/zh2en/{task_id}",
        json=payload
    )

    if response.status_code != 202:
        print(f"Error response: {response.text}")
    assert response.status_code == 202
    data = response.json()

    # Check response structure
    assert data["code"] == "Accepted"
    assert data["message"] == "task accepted"
    assert "data" in data
    assert "requestId" in data

    # Check task data
    task_data = data["data"]
    assert task_data["taskId"] == task_id
    assert task_data["status"] == "pending"
    assert task_data["ttlSeconds"] == 600


def test_submit_task_invalid_function(client_with_task_manager):
    """Test task submission with invalid function ID."""
    client = client_with_task_manager
    task_id = generate_task_id()
    payload = {
        "input": "Test input"
    }

    response = client.post(
        f"/v1/tasks/invalid_function/{task_id}",
        json=payload
    )

    assert response.status_code == 404
    data = response.json()
    assert data["code"] == "NotFound"
    assert "Function not supported" in data["message"]


def test_submit_task_invalid_task_id_format(client_with_task_manager):
    """Test task submission with invalid task ID format."""
    client = client_with_task_manager
    payload = {
        "input": "Test input"
    }

    # Test missing prefix
    response = client.post(
        "/v1/tasks/zh2en/invalid_task_id",
        json=payload
    )
    assert response.status_code == 400
    data = response.json()
    assert data["code"] == "BadRequest"
    assert "Invalid task ID format" in data["message"]


def test_submit_task_with_request_id(client_with_task_manager):
    """Test task submission respects X-Request-Id header."""
    client = client_with_task_manager
    task_id = generate_task_id()
    test_request_id = "req_test123456789"
    payload = {
        "input": "Test input"
    }

    response = client.post(
        f"/v1/tasks/zh2en/{task_id}",
        json=payload,
        headers={"X-Request-Id": test_request_id}
    )

    assert response.status_code == 202
    data = response.json()
    assert data["requestId"] == test_request_id