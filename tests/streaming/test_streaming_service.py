"""Tests for Streaming Service."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.models.task import TaskRecord, TaskStatus, TaskError
from src.app.services.streaming import StreamingService


@pytest.fixture
def mock_task_manager():
    """Create a mock task manager."""
    manager = AsyncMock()
    manager.get_task = AsyncMock()
    manager.update_task_status = AsyncMock()
    return manager


@pytest.fixture
def mock_executor():
    """Create a mock DeepSeek executor."""
    executor = AsyncMock()
    executor.execute_function_stream = AsyncMock()
    return executor


@pytest.fixture
def streaming_service(mock_task_manager):
    """Create a streaming service instance."""
    with patch('src.app.services.streaming.get_deepseek_executor') as mock_get_executor:
        mock_get_executor.return_value = AsyncMock()
        service = StreamingService(mock_task_manager)
        return service


@pytest.fixture
def mock_response_writer():
    """Create a mock response writer."""
    writer = AsyncMock()
    writer.write = AsyncMock()
    writer.flush = AsyncMock()
    return writer


@pytest.fixture
def sample_task():
    """Create a sample task."""
    return TaskRecord(
        task_id="tsk_1234567890ABCDEFGHJKMNPQRST",
        function="zh2en",
        input="测试文本",
        options=None,
        status=TaskStatus.PENDING
    )


@pytest.fixture
def running_task():
    """Create a running task."""
    return TaskRecord(
        task_id="tsk_1234567890ABCDEFGHJKMNPQRS",
        function="en2zh",
        input="Hello world",
        options=None,
        status=TaskStatus.RUNNING
    )


@pytest.fixture
def completed_task():
    """Create a completed task."""
    return TaskRecord(
        task_id="tsk_1234567890ABCDEFGHJKMNPQR",
        function="summarize",
        input="Long text to summarize",
        options={"format": "paragraph", "length": "medium"},
        status=TaskStatus.SUCCEEDED,
        result="Summary of the text"
    )


@pytest.fixture
def failed_task():
    """Create a failed task."""
    return TaskRecord(
        task_id="tsk_1234567890ABCDEFGHJKMNPQQ",
        function="zh2en",
        input="测试文本",
        options=None,
        status=TaskStatus.FAILED,
        error=TaskError(code="ExecutionError", message="Function execution failed")
    )


class TestStreamingService:
    """Test cases for StreamingService."""

    @pytest.mark.asyncio
    async def test_create_task_stream_task_not_found(self, streaming_service):
        """Test handling of non-existent task."""
        streaming_service.task_manager.get_task.return_value = None

        stream_gen = streaming_service.create_task_stream("tsk_invalid", "req_123")

        # Verify it's an async generator
        assert hasattr(stream_gen, '__anext__')
        assert hasattr(stream_gen, '__aiter__')

        # Consume the generator
        stream_content = [content async for content in stream_gen]

        # Should generate an error event
        assert len(stream_content) == 1
        assert "event: error" in stream_content[0]
        assert "NotFound" in stream_content[0]
        assert "Task not found or expired" in stream_content[0]

    @pytest.mark.asyncio
    async def test_create_task_stream_basic_flow(self, streaming_service, sample_task):
        """Test basic flow of task stream creation."""
        streaming_service.task_manager.get_task.return_value = sample_task

        # Create stream generator
        stream_gen = streaming_service.create_task_stream(sample_task.task_id, "req_123")

        # Verify it's an async generator
        assert hasattr(stream_gen, '__anext__')
        assert hasattr(stream_gen, '__aiter__')

        # Get first few chunks
        stream_iter = stream_gen.__aiter__()
        first_chunk = await stream_iter.__anext__()

        # Should start with info event for pending task
        assert "event: info" in first_chunk
        assert "waiting" in first_chunk

        # Verify that the task manager was called
        streaming_service.task_manager.get_task.assert_called_with(sample_task.task_id)

    
    def test_get_streaming_service_singleton(self, mock_task_manager):
        """Test that get_streaming_service returns the same instance."""
        with patch('src.app.services.streaming.StreamingService') as mock_service_class:
            mock_service = MagicMock()
            mock_service_class.return_value = mock_service

            # Import the function to test
            from src.app.services.streaming import get_streaming_service

            # First call should create instance
            service1 = get_streaming_service(mock_task_manager)
            mock_service_class.assert_called_once_with(mock_task_manager)

            # Reset mock
            mock_service_class.reset_mock()

            # Second call should return same instance
            service2 = get_streaming_service(mock_task_manager)
            mock_service_class.assert_not_called()  # Should not be called again

            # Should be the same instance
            assert service1 is service2

    @pytest.mark.asyncio
    async def test_create_task_stream_succeeded_task(self, streaming_service, completed_task):
        """Test streaming a succeeded task returns cached result with done event."""
        streaming_service.task_manager.get_task.return_value = completed_task

        stream_gen = streaming_service.create_task_stream(completed_task.task_id, "req_123")
        stream_content = [content async for content in stream_gen]

        # Should generate info event with result and done event
        assert len(stream_content) == 2

        # First event should be info with completed status and result
        assert "event: info" in stream_content[0]
        assert '"status": "completed"' in stream_content[0] or '"status":"completed"' in stream_content[0]
        assert '"result": "Summary of the text"' in stream_content[0] or '"result":"Summary of the text"' in stream_content[0]

        # Second event should be done with completed status
        assert "event: done" in stream_content[1]
        assert '"status": "completed"' in stream_content[1] or '"status":"completed"' in stream_content[1]

    @pytest.mark.asyncio
    async def test_create_task_stream_failed_task(self, streaming_service, failed_task):
        """Test streaming a failed task returns cached error with done event."""
        streaming_service.task_manager.get_task.return_value = failed_task

        stream_gen = streaming_service.create_task_stream(failed_task.task_id, "req_123")
        stream_content = [content async for content in stream_gen]

        # Should generate error event and done event
        assert len(stream_content) == 2

        # First event should be error with failure details
        assert "event: error" in stream_content[0]
        assert '"code": "ExecutionError"' in stream_content[0] or '"code":"ExecutionError"' in stream_content[0]
        assert '"message": "Function execution failed"' in stream_content[0] or '"message":"Function execution failed"' in stream_content[0]

        # Second event should be done with failed status
        assert "event: done" in stream_content[1]
        assert '"status": "failed"' in stream_content[1] or '"status":"failed"' in stream_content[1]

    @pytest.mark.asyncio
    async def test_create_task_stream_failed_task_without_error_details(self, streaming_service):
        """Test streaming a failed task without error details."""
        failed_task_no_details = TaskRecord(
            task_id="tsk_no_error_details",
            function="test_func",
            input="test input",
            options=None,
            status=TaskStatus.FAILED,
            error=None
        )
        streaming_service.task_manager.get_task.return_value = failed_task_no_details

        stream_gen = streaming_service.create_task_stream(failed_task_no_details.task_id, "req_123")
        stream_content = [content async for content in stream_gen]

        # Should generate error event with unknown error and done event
        assert len(stream_content) == 2

        # First event should be error with unknown details
        assert "event: error" in stream_content[0]
        assert '"code": "UnknownError"' in stream_content[0] or '"code":"UnknownError"' in stream_content[0]
        assert '"message": "Task failed"' in stream_content[0] or '"message":"Task failed"' in stream_content[0]

        # Second event should be done with failed status
        assert "event: done" in stream_content[1]
        assert '"status": "failed"' in stream_content[1] or '"status":"failed"' in stream_content[1]