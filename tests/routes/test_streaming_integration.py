"""Integration tests for streaming API - simplified version."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.app.main import app


class TestStreamingIntegration:
    """Integration tests for streaming functionality."""

    def setup_method(self):
        """Set up test method."""
        self.client = TestClient(app)

    def setup_streaming_mocks(self, client, task_status="pending"):
        """Set up mocks for streaming tests."""
        # Setup task manager mock
        mock_task_manager = AsyncMock()
        mock_task = MagicMock()
        mock_task.status = task_status
        mock_task_manager.get_task.return_value = mock_task

        # Setup streaming service mock
        mock_streaming_service = MagicMock()

        # Set up app state
        app.state.task_manager = mock_task_manager

        return mock_task_manager, mock_streaming_service, mock_task

    def test_successful_stream_subscription(self):
        """Test successful stream subscription."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ1"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks
            mock_task_manager, mock_streaming_service, mock_task = self.setup_streaming_mocks(self.client, "pending")

            # Mock streaming response
            async def mock_stream():
                yield "event: info\ndata: {\"status\":\"waiting\"}\n\n"
                yield "event: info\ndata: {\"status\":\"running\"}\n\n"
                yield "event: data\ndata: {\"content\":\"Hello\"}\n\n"
                yield "event: data\ndata: {\"content\":\" world\"}\n\n"
                yield "event: done\ndata: {\"status\":\"completed\"}\n\n"

            mock_streaming_service.create_task_stream.return_value = mock_stream()
            mock_get_ss.return_value = mock_streaming_service

            # Make request
            response = self.client.post(
                "/v1/stream",
                json=request_data,
                headers={"Accept": "text/event-stream"}
            )

            # Assertions
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["cache-control"] == "no-cache"
            assert response.headers["connection"] == "keep-alive"
            assert response.headers["x-accel-buffering"] == "no"
            assert "x-request-id" in response.headers

            # Verify service was called
            mock_get_ss.assert_called_once()
            mock_streaming_service.create_task_stream.assert_called_once()

    def test_task_not_found_error(self):
        """Test stream subscription with non-existent task."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ2"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for non-existent task
            mock_task_manager, mock_streaming_service, mock_task = self.setup_streaming_mocks(self.client, "pending")
            mock_task_manager.get_task.return_value = None
            mock_get_ss.return_value = mock_streaming_service

            response = self.client.post("/v1/stream", json=request_data)

            assert response.status_code == 404
            response_json = response.json()
            assert response_json["code"] == "NotFound"
            assert "Task not found or expired" in response_json["message"]

    def test_task_already_completed_error(self):
        """Test stream subscription with completed task."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ3"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for completed task
            mock_task_manager, mock_streaming_service, mock_task = self.setup_streaming_mocks(self.client, "succeeded")
            mock_get_ss.return_value = mock_streaming_service

            response = self.client.post("/v1/stream", json=request_data)

            assert response.status_code == 409
            response_json = response.json()
            assert response_json["code"] == "Conflict"
            assert "Task already completed" in response_json["message"]

    def test_invalid_task_id_format(self):
        """Test stream subscription with invalid task ID."""
        request_data = {"taskId": "invalid_task_id"}

        response = self.client.post("/v1/stream", json=request_data)

        assert response.status_code == 422
        response_json = response.json()
        assert "Invalid request parameters" in response_json["message"]
        assert "taskId" in str(response_json["details"])

    def test_missing_task_id(self):
        """Test stream subscription with missing task ID."""
        request_data = {}

        response = self.client.post("/v1/stream", json=request_data)

        assert response.status_code == 422

    def test_invalid_json(self):
        """Test stream subscription with invalid JSON."""
        invalid_json = "{ invalid json"

        response = self.client.post(
            "/v1/stream",
            data=invalid_json,
            headers={"content-type": "application/json"}
        )

        assert response.status_code == 422

    def test_stream_with_running_task(self):
        """Test streaming with a running task."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ5"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for running task
            mock_task_manager, mock_streaming_service, mock_task = self.setup_streaming_mocks(self.client, "running")

            # Mock streaming response for running task
            async def mock_stream():
                yield "event: info\ndata: {\"status\":\"running\"}\n\n"
                yield "event: data\ndata: {\"content\":\"Processing...\"}\n\n"
                yield "event: done\ndata: {\"status\":\"completed\"}\n\n"

            mock_streaming_service.create_task_stream.return_value = mock_stream()
            mock_get_ss.return_value = mock_streaming_service

            response = self.client.post("/v1/stream", json=request_data)

            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")

    def test_stream_with_completed_successful_task(self):
        """Test streaming with a completed successful task."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ6"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for completed task
            mock_task_manager, mock_streaming_service, mock_task = self.setup_streaming_mocks(self.client, "succeeded")
            mock_task.result = "Translation result"

            response = self.client.post("/v1/stream", json=request_data)

            # Should return 409 for completed tasks (they can't be streamed)
            assert response.status_code == 409
            response_json = response.json()
            assert response_json["code"] == "Conflict"
            assert "Task already completed" in response_json["message"]

    def test_stream_with_completed_failed_task(self):
        """Test streaming with a completed failed task."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ7"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for failed task
            mock_task_manager, mock_streaming_service, mock_task = self.setup_streaming_mocks(self.client, "failed")
            mock_task.error = MagicMock()
            mock_task.error.code = "ExecutionError"
            mock_task.error.message = "API error occurred"

            response = self.client.post("/v1/stream", json=request_data)

            # Should return 409 for completed tasks (they can't be streamed)
            assert response.status_code == 409
            response_json = response.json()
            assert response_json["code"] == "Conflict"
            assert "Task already completed" in response_json["message"]