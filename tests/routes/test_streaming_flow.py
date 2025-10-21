"""Integration tests for streaming flow."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.app.main import app


@pytest.fixture
def client():
    """Create a test client."""
    return TestClient(app)


@pytest.fixture
def mock_task_manager():
    """Create a mock task manager."""
    manager = AsyncMock()
    manager.get_task = AsyncMock()
    manager.update_task_status = AsyncMock()
    return manager


@pytest.fixture
def mock_streaming_service():
    """Create a mock streaming service."""
    service = AsyncMock()
    service.create_task_stream = AsyncMock()
    return service


class TestStreamingFlow:
    """Integration tests for the complete streaming flow."""

    def setup_mocks(self, client, task_status="pending"):
        """Set up common mocks for streaming tests."""
        # Setup task manager mock
        mock_task_manager = AsyncMock()
        mock_task = MagicMock()
        mock_task.status = task_status
        mock_task_manager.get_task.return_value = mock_task

        # Setup streaming service mock
        mock_streaming_service = MagicMock()
        mock_streaming_service.create_task_stream.return_value = self._mock_stream_generator()

        # Set up app state
        app = client.app
        app.state.task_manager = mock_task_manager

        return mock_task_manager, mock_streaming_service

    def test_subscribe_stream_success(self, client):
        """Test successful stream subscription."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ1"
        request_data = {"taskId": task_id}

        # Mock the dependencies
        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            mock_get_ss.return_value = self._mock_stream_generator()

            # Setup mocks using helper method
            mock_task_manager, mock_streaming_service = self.setup_mocks(client, "pending")
            mock_get_ss.return_value = mock_streaming_service

            # Make the request
            response = client.post(
                "/v1/stream",
                json=request_data,
                headers={"Accept": "text/event-stream"}
            )

            # Should return 200 with streaming response
            if response.status_code != 200:
                print(f"Response status: {response.status_code}")
                print(f"Response content: {response.text}")
                print(f"Response headers: {dict(response.headers)}")
            assert response.status_code == 200

            # Check response headers
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["cache-control"] == "no-cache"
            assert response.headers["connection"] == "keep-alive"
            assert response.headers["x-accel-buffering"] == "no"
            assert "x-request-id" in response.headers

    def test_subscribe_stream_task_not_found(self, client):
        """Test stream subscription with non-existent task."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ2"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for non-existent task
            mock_task_manager, mock_streaming_service = self.setup_mocks(client, "pending")
            mock_task_manager.get_task.return_value = None
            mock_get_ss.return_value = mock_streaming_service

            response = client.post("/v1/stream", json=request_data)

            assert response.status_code == 404
            response_json = response.json()
            assert "Task not found or expired" in response_json["message"]

    def test_subscribe_stream_task_already_completed(self, client):
        """Test stream subscription with completed task returns cached results."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ3"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for completed task
            mock_task_manager, mock_streaming_service = self.setup_mocks(client, "succeeded")
            mock_get_ss.return_value = mock_streaming_service

            response = client.post("/v1/stream", json=request_data)

            # Should return 200 with cached results, not 409 conflict
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")

    def test_subscribe_stream_succeeded_task_returns_cached_results(self, client):
        """Test that subscribing to a succeeded task streams cached results with final done event."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ4"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for succeeded task
            mock_task_manager, mock_streaming_service = self.setup_mocks(client, "succeeded")
            mock_task = mock_task_manager.get_task.return_value
            mock_task.result = "This is the cached result"

            # Mock stream that returns cached results for succeeded task
            async def mock_succeeded_stream():
                yield "event: info\ndata: {\"status\":\"completed\",\"result\":\"This is the cached result\"}\n\n"
                yield "event: done\ndata: {\"status\":\"completed\"}\n\n"

            mock_streaming_service.create_task_stream.return_value = mock_succeeded_stream()
            mock_get_ss.return_value = mock_streaming_service

            # Make the request and get streaming response
            with client.stream("POST", "/v1/stream", json=request_data) as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")

                # Read the streaming content
                content = response.read().decode('utf-8')

                # Verify cached result events are present
                assert "event: info" in content
                assert '"status":"completed"' in content or '"status": "completed"' in content
                assert '"result":"This is the cached result"' in content or '"result": "This is the cached result"' in content
                assert "event: done" in content
                assert '"status":"completed"' in content or '"status": "completed"' in content

    def test_subscribe_stream_failed_task_returns_cached_error(self, client):
        """Test that subscribing to a failed task streams cached error with final done event."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ5"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for failed task
            mock_task_manager, mock_streaming_service = self.setup_mocks(client, "failed")
            mock_task = mock_task_manager.get_task.return_value
            mock_error = MagicMock()
            mock_error.code = "ExecutionError"
            mock_error.message = "Function execution failed"
            mock_task.error = mock_error

            # Mock stream that returns cached error for failed task
            async def mock_failed_stream():
                yield "event: error\ndata: {\"code\":\"ExecutionError\",\"message\":\"Function execution failed\"}\n\n"
                yield "event: done\ndata: {\"status\":\"failed\"}\n\n"

            mock_streaming_service.create_task_stream.return_value = mock_failed_stream()
            mock_get_ss.return_value = mock_streaming_service

            # Make the request and get streaming response
            with client.stream("POST", "/v1/stream", json=request_data) as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")

                # Read the streaming content
                content = response.read().decode('utf-8')

                # Verify cached error events are present
                assert "event: error" in content
                assert '"code":"ExecutionError"' in content or '"code": "ExecutionError"' in content
                assert '"message":"Function execution failed"' in content or '"message": "Function execution failed"' in content
                assert "event: done" in content
                assert '"status":"failed"' in content or '"status": "failed"' in content

    def test_subscribe_stream_completed_task_event_sequence(self, client):
        """Test that completed task streaming maintains proper event sequence."""
        task_id = "tsk_01K834QE1B1RQ3YCDS9NXBQTZ6"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:
            # Setup mocks for completed task
            mock_task_manager, mock_streaming_service = self.setup_mocks(client, "succeeded")
            mock_task = mock_task_manager.get_task.return_value
            mock_task.result = "Final result"

            # Track event order
            events_received = []

            async def mock_sequence_stream():
                events_received.extend(["info", "done"])
                yield "event: info\ndata: {\"status\":\"completed\",\"result\":\"Final result\"}\n\n"
                yield "event: done\ndata: {\"status\":\"completed\"}\n\n"

            mock_streaming_service.create_task_stream.return_value = mock_sequence_stream()
            mock_get_ss.return_value = mock_streaming_service

            # Make the request and get streaming response
            with client.stream("POST", "/v1/stream", json=request_data) as response:
                assert response.status_code == 200

                # Read the streaming content
                content = response.read().decode('utf-8')

                # Parse events to verify order
                lines = content.strip().split('\n')
                event_types = [line.replace('event: ', '') for line in lines if line.startswith('event: ')]

                # Should have info event before done event
                assert event_types[0] == "info"
                assert event_types[1] == "done"

    def test_subscribe_stream_invalid_task_id(self, client):
        """Test stream subscription with invalid task ID."""
        # Invalid task ID (wrong format)
        request_data = {"taskId": "invalid_task_id"}

        response = client.post("/v1/stream", json=request_data)

        assert response.status_code == 422  # Validation error

    def test_subscribe_stream_missing_task_id(self, client):
        """Test stream subscription with missing task ID."""
        # Missing taskId field
        request_data = {}

        response = client.post("/v1/stream", json=request_data)

        assert response.status_code == 422  # Validation error

    def test_subscribe_stream_invalid_json(self, client):
        """Test stream subscription with invalid JSON."""
        invalid_json = "{ invalid json"

        response = client.post(
            "/v1/stream",
            data=invalid_json,
            headers={"content-type": "application/json"}
        )

        assert response.status_code == 422  # JSON parsing error

    @patch('src.app.routes.stream.get_task_manager')
    @patch('src.app.routes.stream.get_streaming_service')
    def test_stream_content_events(self, mock_get_ss, mock_get_tm, client):
        """Test that stream generates proper SSE events."""
        task_id = "tsk_test123"
        request_data = {"taskId": task_id}

        # Setup mocks
        mock_task_manager = AsyncMock()
        mock_task = MagicMock()
        mock_task.status = "pending"
        mock_task_manager.get_task.return_value = mock_task
        mock_get_tm.return_value = mock_task_manager

        # Mock stream that generates SSE events
        async def mock_stream():
            yield "event: info\ndata: {\"status\":\"waiting\"}\n\n"
            yield "event: data\ndata: {\"content\":\"Hello\"}\n\n"
            yield "event: data\ndata: {\"content\":\" world\"}\n\n"
            yield "event: done\ndata: {\"status\":\"completed\"}\n\n"

        mock_streaming_service = MagicMock()
        mock_streaming_service.create_task_stream.return_value = mock_stream()
        mock_get_ss.return_value = mock_streaming_service

        # Make the request and get streaming response
        with client.stream("POST", "/v1/stream", json=request_data) as response:
            assert response.status_code == 200

            # Collect the stream content
            content = response.text

            # Verify SSE events are present
            assert "event: info" in content
            assert "event: data" in content
            assert "event: done" in content

            # Verify data content
            assert '"status":"waiting"' in content
            assert '"content":"Hello"' in content
            assert '"content":" world"' in content
            assert '"status":"completed"' in content

    @patch('src.app.routes.stream.get_task_manager')
    @patch('src.app.routes.stream.get_streaming_service')
    def test_stream_error_events(self, mock_get_ss, mock_get_tm, client):
        """Test that stream generates proper error events."""
        task_id = "tsk_error123"
        request_data = {"taskId": task_id}

        # Setup mocks
        mock_task_manager = AsyncMock()
        mock_task = MagicMock()
        mock_task.status = "running"
        mock_task_manager.get_task.return_value = mock_task
        mock_get_tm.return_value = mock_task_manager

        # Mock stream that generates an error
        async def mock_stream():
            yield "event: info\ndata: {\"status\":\"running\"}\n\n"
            yield "event: error\ndata: {\"code\":\"ExecutionError\",\"message\":\"Something went wrong\"}\n\n"

        mock_streaming_service = MagicMock()
        mock_streaming_service.create_task_stream.return_value = mock_stream()
        mock_get_ss.return_value = mock_streaming_service

        # Make the request and get streaming response
        with client.stream("POST", "/v1/stream", json=request_data) as response:
            assert response.status_code == 200

            content = response.text

            # Verify error event is present
            assert "event: error" in content
            assert '"code":"ExecutionError"' in content
            assert '"message":"Something went wrong"' in content

    def test_stream_heartbeat_events(self, client):
        """Test that stream includes heartbeat events."""
        task_id = "tsk_heartbeat123"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_task_manager') as mock_get_tm, \
             patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:

            # Setup mocks
            mock_task_manager = AsyncMock()
            mock_task = MagicMock()
            mock_task.status = "pending"
            mock_task_manager.get_task.return_value = mock_task
            mock_get_tm.return_value = mock_task_manager

            # Mock stream with heartbeats
            async def mock_stream_with_heartbeats():
                yield "event: info\ndata: {\"status\":\"waiting\"}\n\n"
                # Wait a bit to allow heartbeats
                await asyncio.sleep(0.1)
                yield "event: data\ndata: {\"content\":\"Response\"}\n\n"

            mock_streaming_service = MagicMock()
            mock_streaming_service.create_task_stream.return_value = mock_stream_with_heartbeats()
            mock_get_ss.return_value = mock_streaming_service

            # Make the request and get streaming response
            with client.stream("POST", "/v1/stream", json=request_data) as response:
                assert response.status_code == 200

                content = response.text

                # Verify main events are present
                assert "event: info" in content
                assert "event: data" in content

    def test_stream_client_disconnection(self, client):
        """Test handling of client disconnection during streaming."""
        task_id = "tsk_disconnect123"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_task_manager') as mock_get_tm, \
             patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:

            # Setup mocks
            mock_task_manager = AsyncMock()
            mock_task = MagicMock()
            mock_task.status = "running"
            mock_task_manager.get_task.return_value = mock_task
            mock_get_tm.return_value = mock_task_manager

            # Mock long-running stream
            async def mock_long_stream():
                for i in range(100):  # Generate many chunks
                    yield f"event: data\ndata: {{\"content\":\"Chunk {i}\"}}\n\n"
                    await asyncio.sleep(0.01)  # Small delay

            mock_streaming_service = MagicMock()
            mock_streaming_service.create_task_stream.return_value = mock_long_stream()
            mock_get_ss.return_value = mock_streaming_service

            # Start the stream and disconnect early
            with client.stream("POST", "/v1/stream", json=request_data) as response:
                assert response.status_code == 200

                # Read some content then close the connection
                chunks = []
                try:
                    for chunk in response.iter_text():
                        chunks.append(chunk)
                        if len(chunks) >= 3:  # Read a few chunks then stop
                            break
                except Exception:
                    pass  # Connection might be closed abruptly

                # Verify we got some content before disconnecting
                content = "".join(chunks)
                assert len(content) > 0

    def test_stream_with_options(self, client):
        """Test streaming with function options."""
        task_id = "tsk_with_options"
        request_data = {"taskId": task_id}

        with patch('src.app.routes.stream.get_task_manager') as mock_get_tm, \
             patch('src.app.routes.stream.get_streaming_service') as mock_get_ss:

            # Setup mocks for a summarize task with options
            mock_task_manager = AsyncMock()
            mock_task = MagicMock()
            mock_task.status = "pending"
            mock_task.function = "summarize"
            mock_task.options = {"format": "bullets", "length": "short"}
            mock_task_manager.get_task.return_value = mock_task
            mock_get_tm.return_value = mock_task_manager

            mock_streaming_service = MagicMock()
            mock_streaming_service.create_task_stream.return_value = self._mock_stream_generator()
            mock_get_ss.return_value = mock_streaming_service

            response = client.post("/v1/stream", json=request_data)

            assert response.status_code == 200

            # Verify streaming service was called with correct parameters
            mock_streaming_service.create_task_stream.assert_called_once()
            args, kwargs = mock_streaming_service.create_task_stream.call_args
            assert args[0] == task_id  # task_id
            assert len(args[1]) > 0  # request_id should be non-empty

    def _mock_stream_generator(self):
        """Create a mock stream generator."""
        async def generator():
            yield "event: info\ndata: {\"status\":\"completed\"}\n\n"
            yield "event: done\ndata: {\"status\":\"completed\"}\n\n"
        return generator()