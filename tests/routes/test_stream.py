"""Test stream router."""

import pytest
from fastapi.testclient import TestClient

from src.app.utils.ids import generate_task_id


def test_stream_subscription_not_found(client_with_task_manager):
    """Test stream subscription with non-existent task ID."""
    client = client_with_task_manager
    fake_task_id = "tsk_01H8X5R4Q2TYF8C5J9S7N4V6PQ"  # Valid format but doesn't exist
    stream_payload = {
        "taskId": fake_task_id
    }

    response = client.post(
        "/v1/stream",
        json=stream_payload,
        headers={"Accept": "text/event-stream"}
    )

    assert response.status_code == 404
    data = response.json()
    assert data["code"] == "NotFound"
    assert "Task tsk_01H8X5R4Q2TYF8C5J9S7N4V6PQ not found" == data["message"]


def test_stream_subscription_invalid_task_id(client_with_task_manager):
    """Test stream subscription with invalid task ID format."""
    client = client_with_task_manager
    stream_payload = {
        "taskId": "invalid_task_id"
    }

    response = client.post(
        "/v1/stream",
        json=stream_payload,
        headers={"Accept": "text/event-stream"}
    )

    assert response.status_code == 422
    data = response.json()
    assert data["code"] == "UnprocessableEntity"
    assert "requestId" in data


def test_stream_headers(client_with_task_manager):
    """Test stream response headers."""
    client = client_with_task_manager
    task_id = generate_task_id()

    # Submit task
    response = client.post(
        f"/v1/tasks/zh2en/{task_id}",
        json={"input": "Test"}
    )
    assert response.status_code == 202

    # Subscribe to stream
    response = client.post(
        "/v1/stream",
        json={"taskId": task_id},
        headers={"Accept": "text/event-stream"}
    )

    # Should either get streaming response or conflict (if task already completed)
    if response.status_code == 200:
        assert "text/event-stream" in response.headers.get("content-type", "")
        assert response.headers.get("Cache-Control") == "no-cache"
        assert response.headers.get("Connection") == "keep-alive"
    else:
        # Task might have completed already
        assert response.status_code == 409
