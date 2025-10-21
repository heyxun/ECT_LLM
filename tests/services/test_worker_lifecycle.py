"""Test worker lifecycle and task execution."""

import asyncio

import pytest

from src.app.models.task import TaskStatus
from src.app.services.queue import TaskManager
from src.app.services.worker import TaskWorker


class TestTaskWorkerLifecycle:
    """Test task worker lifecycle."""

    @pytest.fixture
    async def task_manager(self):
        """Create a task manager for testing."""
        manager = TaskManager(max_queue_size=5)
        yield manager
        await manager.shutdown()

    @pytest.fixture
    async def task_worker(self, task_manager):
        """Create a task worker for testing."""
        worker = TaskWorker(task_manager)
        await worker.start()
        yield worker
        await worker.stop()

    @pytest.mark.asyncio
    async def test_worker_start_stop(self, task_manager):
        """Test worker start and stop."""
        worker = TaskWorker(task_manager)
        assert not worker.worker_tasks

        await worker.start()
        assert len(worker.worker_tasks) == worker.max_workers

        await worker.stop()
        assert len(worker.worker_tasks) == 0

    @pytest.mark.asyncio
    async def test_worker_execute_task(self, task_worker, task_manager):
        """Test worker executing a task."""
        # Submit a task
        task = await task_manager.submit_task(
            task_id="tsk_worker_test",
            function="zh2en",
            input_text="今天天气不错",
        )

        # Wait a bit for task to be processed
        await asyncio.sleep(0.2)

        # Check task result
        updated_task = await task_manager.get_task(task.task_id)
        assert updated_task.status == TaskStatus.SUCCEEDED
        assert updated_task.result == "[EN] 今天天气不错"

    @pytest.mark.asyncio
    async def test_worker_multiple_tasks(self, task_worker, task_manager):
        """Test worker processing multiple tasks."""
        task_ids = []
        # Submit multiple tasks
        for i in range(3):
            task = await task_manager.submit_task(
                task_id=f"tsk_multi_{i}",
                function="zh2en",
                input_text=f"测试输入 {i}",
            )
            task_ids.append(task.task_id)

        # Wait for all tasks to be processed
        await asyncio.sleep(0.5)

        # Check all tasks completed
        for task_id in task_ids:
            task = await task_manager.get_task(task_id)
            assert task.status == TaskStatus.SUCCEEDED
            assert task.result.startswith("[EN]")

    @pytest.mark.asyncio
    async def test_worker_concurrent_limit(self, task_manager):
        """Test worker respects concurrent execution limit."""
        # Create a slow executor
        async def slow_executor(function: str, input_text: str, options):
            await asyncio.sleep(0.1)  # Simulate slow work
            return f"Processed: {input_text}"

        worker = TaskWorker(task_manager, executor=slow_executor)
        await worker.start()

        try:
            # Submit more tasks than workers
            task_count = worker.max_workers + 2
            for i in range(task_count):
                await task_manager.submit_task(
                    task_id=f"tsk_concurrent_{i}",
                    function="zh2en",
                    input_text=f"input {i}",
                )

            # Wait a bit and check running count
            await asyncio.sleep(0.05)
            stats = await worker.get_worker_stats()
            assert stats["running_tasks"] <= worker.max_workers

            # Wait for completion
            await asyncio.sleep(0.3)

            # All tasks should be completed
            info = await task_manager.get_queue_info()
            assert info["task_counts"].get("succeeded", 0) == task_count

        finally:
            await worker.stop()

    @pytest.mark.asyncio
    async def test_worker_timeout(self, task_manager):
        """Test worker handles task timeout."""
        # Create a slow executor that exceeds timeout
        async def timeout_executor(function: str, input_text: str, options):
            await asyncio.sleep(2.0)  # Longer than default timeout
            return "Should not reach here"

        # Create worker with short timeout
        worker = TaskWorker(task_manager, executor=timeout_executor)
        worker.running_timeout = 0.1  # Very short timeout
        await worker.start()

        try:
            # Submit task that will timeout
            task = await task_manager.submit_task(
                task_id="tsk_timeout_test",
                function="zh2en",
                input_text="test input",
            )

            # Wait for timeout to occur
            await asyncio.sleep(0.2)

            # Check task failed due to timeout
            updated_task = await task_manager.get_task(task.task_id)
            assert updated_task.status == TaskStatus.FAILED
            assert updated_task.error.code == "Timeout"
            assert "timed out" in updated_task.error.message.lower()

        finally:
            await worker.stop()

    @pytest.mark.asyncio
    async def test_worker_error_handling(self, task_manager):
        """Test worker handles executor errors gracefully."""
        # Create executor that raises exception
        async def error_executor(function: str, input_text: str, options):
            raise ValueError("Simulated execution error")

        worker = TaskWorker(task_manager, executor=error_executor)
        await worker.start()

        try:
            # Submit task that will fail
            task = await task_manager.submit_task(
                task_id="tsk_error_test",
                function="zh2en",
                input_text="test input",
            )

            # Wait for error to be processed
            await asyncio.sleep(0.2)

            # Check task failed due to error
            updated_task = await task_manager.get_task(task.task_id)
            assert updated_task.status == TaskStatus.FAILED
            assert updated_task.error.code == "InternalError"
            assert "Simulated execution error" in updated_task.error.message

        finally:
            await worker.stop()

    @pytest.mark.asyncio
    async def test_worker_stats(self, task_worker):
        """Test worker statistics."""
        stats = await task_worker.get_worker_stats()
        assert "max_workers" in stats
        assert "active_workers" in stats
        assert "running_tasks" in stats
        assert "shutdown_requested" in stats
        assert stats["max_workers"] > 0
        assert not stats["shutdown_requested"]