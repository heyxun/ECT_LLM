"""Integration tests for DeepSeek components with mock server."""

import asyncio
import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.app.models.task import TaskRecord, TaskStatus
from src.app.services.deepseek_client import DeepSeekClient
from src.app.services.deepseek_executor import DeepSeekExecutor
from src.app.services.queue import TaskManager
from src.app.services.worker import TaskWorker


class TestDeepSeekIntegration:
    """Integration tests for DeepSeek components."""

    @pytest.fixture
    def mock_server_response(self):
        """Create a mock server response."""
        return {
            "choices": [
                {
                    "message": {
                        "content": "Mock response"
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_tokens": 15
            }
        }

    @pytest.fixture
    async def task_manager(self):
        """Create a task manager for testing."""
        manager = TaskManager()
        await manager.start()
        yield manager
        await manager.stop()

    @pytest.mark.asyncio
    async def test_end_to_end_translation_workflow(self, task_manager, mock_server_response):
        """Test complete translation workflow from task creation to result."""
        # Setup mock DeepSeek client
        with patch('src.app.services.deepseek_executor.get_deepseek_client') as mock_get_client:
            mock_client = AsyncMock()
            mock_client.chat_completion.return_value = mock_server_response
            mock_get_client.return_value = mock_client

            # Create task worker with DeepSeek executor
            worker = TaskWorker(task_manager)
            await worker.start()

            try:
                # Submit a translation task
                task_record = await task_manager.submit_task(
                    function="zh2en",
                    input_text="你好世界",
                    options=None
                )
                task_id = task_record.task_id

                # Wait for task completion
                max_attempts = 50
                for _ in range(max_attempts):
                    task = await task_manager.get_task(task_id)
                    if task.status in [TaskStatus.SUCCEEDED, TaskStatus.FAILED]:
                        break
                    await asyncio.sleep(0.1)

                # Verify task completed successfully
                task = await task_manager.get_task(task_id)
                assert task.status == TaskStatus.SUCCEEDED
                assert task.result == "Mock response"
                assert task.error is None

                # Verify DeepSeek client was called correctly
                mock_client.chat_completion.assert_called_once()
                call_args = mock_client.chat_completion.call_args
                assert call_args[1]["temperature"] == 0.3
                messages = call_args[0][0]
                assert len(messages) == 2
                assert "你好世界" in messages[1]["content"]

            finally:
                await worker.stop()

    @pytest.mark.asyncio
    async def test_end_to_end_summarization_workflow(self, task_manager, mock_server_response):
        """Test complete summarization workflow."""
        # Setup mock DeepSeek client
        with patch('src.app.services.deepseek_executor.get_deepseek_client') as mock_get_client:
            mock_client = AsyncMock()
            mock_client.chat_completion.return_value = mock_server_response
            mock_get_client.return_value = mock_client

            # Create task worker
            worker = TaskWorker(task_manager)
            await worker.start()

            try:
                # Submit a summarization task
                task_record = await task_manager.submit_task(
                    function="summarize",
                    input_text="This is a long text that needs to be summarized.",
                    options={"format": "bullets", "length": "medium"}
                )
                task_id = task_record.task_id

                # Wait for task completion
                max_attempts = 50
                for _ in range(max_attempts):
                    task = await task_manager.get_task(task_id)
                    if task.status in [TaskStatus.SUCCEEDED, TaskStatus.FAILED]:
                        break
                    await asyncio.sleep(0.1)

                # Verify task completed successfully
                task = await task_manager.get_task(task_id)
                assert task.status == TaskStatus.SUCCEEDED
                assert task.result == "Mock response"

                # Verify DeepSeek client was called with correct parameters
                mock_client.chat_completion.assert_called_once()
                call_args = mock_client.chat_completion.call_args
                assert call_args[1]["temperature"] == 0.5

            finally:
                await worker.stop()

    @pytest.mark.asyncio
    async def test_error_handling_workflow(self, task_manager):
        """Test error handling in complete workflow."""
        # Setup mock DeepSeek client to raise an error
        with patch('src.app.services.deepseek_executor.get_deepseek_client') as mock_get_client:
            from src.app.services.deepseek_client import DeepSeekAPIError
            mock_client = AsyncMock()
            mock_client.chat_completion.side_effect = DeepSeekAPIError(
                "API Error", "rate_limit_exceeded", "rate_limit"
            )
            mock_get_client.return_value = mock_client

            # Create task worker
            worker = TaskWorker(task_manager)
            await worker.start()

            try:
                # Submit a task that will fail
                task_record = await task_manager.submit_task(
                    function="zh2en",
                    input_text="Hello world",
                    options=None
                )
                task_id = task_record.task_id

                # Wait for task completion (should be failure)
                max_attempts = 50
                for _ in range(max_attempts):
                    task = await task_manager.get_task(task_id)
                    if task.status in [TaskStatus.SUCCEEDED, TaskStatus.FAILED]:
                        break
                    await asyncio.sleep(0.1)

                # Verify task failed with proper error
                task = await task_manager.get_task(task_id)
                assert task.status == TaskStatus.FAILED
                assert task.error is not None
                assert task.error.error_code == "APIError"
                assert task.error.error_type == "deepseek_api"
                assert "rate_limit_exceeded" in task.error.metadata["api_error_type"]

            finally:
                await worker.stop()

    @pytest.mark.asyncio
    async def test_concurrent_task_execution(self, task_manager, mock_server_response):
        """Test concurrent execution of multiple tasks."""
        # Setup mock DeepSeek client
        with patch('src.app.services.deepseek_executor.get_deepseek_client') as mock_get_client:
            mock_client = AsyncMock()
            mock_client.chat_completion.return_value = mock_server_response
            mock_get_client.return_value = mock_client

            # Create task worker with multiple workers
            with patch('src.app.services.settings.workers', 3):
                worker = TaskWorker(task_manager)
                await worker.start()

                try:
                    # Submit multiple tasks concurrently
                    task_ids = []
                    for i in range(5):
                        task_record = await task_manager.submit_task(
                            function="zh2en",
                            input_text=f"测试文本 {i}",
                            options=None
                        )
                        task_ids.append(task_record.task_id)

                    # Wait for all tasks to complete
                    max_attempts = 100
                    completed_tasks = []
                    for _ in range(max_attempts):
                        for task_id in task_ids:
                            if task_id not in completed_tasks:
                                task = await task_manager.get_task(task_id)
                                if task.status in [TaskStatus.SUCCEEDED, TaskStatus.FAILED]:
                                    completed_tasks.append(task_id)

                        if len(completed_tasks) == len(task_ids):
                            break
                        await asyncio.sleep(0.1)

                    # Verify all tasks completed successfully
                    assert len(completed_tasks) == 5
                    for task_id in task_ids:
                        task = await task_manager.get_task(task_id)
                        assert task.status == TaskStatus.SUCCEEDED
                        assert task.result == "Mock response"

                    # Verify DeepSeek client was called for each task
                    assert mock_client.chat_completion.call_count == 5

                finally:
                    await worker.stop()

    @pytest.mark.asyncio
    async def test_json_summarization_validation(self, task_manager):
        """Test JSON format validation in summarization."""
        # Setup mock DeepSeek client with invalid JSON
        with patch('src.app.services.deepseek_executor.get_deepseek_client') as mock_get_client:
            mock_client = AsyncMock()
            mock_client.chat_completion.return_value = {
                "choices": [
                    {"message": {"content": '{"invalid": "structure"}'}}
                ]
            }
            mock_get_client.return_value = mock_client

            # Create task worker
            worker = TaskWorker(task_manager)
            await worker.start()

            try:
                # Submit a summarization task with JSON format
                task_record = await task_manager.submit_task(
                    function="summarize",
                    input_text="Text to summarize",
                    options={"format": "json_struct", "length": "short"}
                )
                task_id = task_record.task_id

                # Wait for task completion (should be failure)
                max_attempts = 50
                for _ in range(max_attempts):
                    task = await task_manager.get_task(task_id)
                    if task.status in [TaskStatus.SUCCEEDED, TaskStatus.FAILED]:
                        break
                    await asyncio.sleep(0.1)

                # Verify task failed due to invalid JSON structure
                task = await task_manager.get_task(task_id)
                assert task.status == TaskStatus.FAILED
                assert task.error is not None
                assert task.error.error_code == "APIError"
                assert "Invalid JSON structure" in task.error.error_message

            finally:
                await worker.stop()

    @pytest.mark.asyncio
    async def test_worker_custom_executor(self, task_manager):
        """Test worker with custom executor (for testing)."""
        # Create custom executor that returns predictable results
        async def custom_executor(function, input_text, options):
            if function == "zh2en":
                return f"[EN] {input_text}"
            elif function == "en2zh":
                return f"[中文] {input_text}"
            elif function == "summarize":
                return f"Summary: {input_text[:50]}..."
            else:
                raise ValueError(f"Unknown function: {function}")

        # Create worker with custom executor
        worker = TaskWorker(task_manager, executor=custom_executor)
        await worker.start()

        try:
            # Test each function type
            test_cases = [
                ("zh2en", "你好世界", None),
                ("en2zh", "Hello world", None),
                ("summarize", "This is a long text that needs summarization.", {"length": "short"})
            ]

            for function, input_text, options in test_cases:
                task_record = await task_manager.submit_task(function, input_text, options)
                task_id = task_record.task_id

                # Wait for completion
                max_attempts = 50
                for _ in range(max_attempts):
                    task = await task_manager.get_task(task_id)
                    if task.status in [TaskStatus.SUCCEEDED, TaskStatus.FAILED]:
                        break
                    await asyncio.sleep(0.1)

                # Verify success
                task = await task_manager.get_task(task_id)
                assert task.status == TaskStatus.SUCCEEDED
                assert task.result is not None

        finally:
            await worker.stop()

    @pytest.mark.asyncio
    async def test_client_connection_management(self):
        """Test proper connection management."""
        client = DeepSeekClient(
            api_key="test_key",
            base_url="https://api.test.com/v1",
            timeout=30.0
        )

        # Test context manager
        async with client as c:
            assert c._client is not None

        # Client should be closed after context
        assert client._client is None

        # Test manual close
        await client._ensure_client()
        assert client._client is not None
        await client.close()
        assert client._client is None