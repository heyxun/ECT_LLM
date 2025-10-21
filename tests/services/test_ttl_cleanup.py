"""Test TTL cleanup functionality."""

import asyncio
from datetime import datetime, timedelta

import pytest

from src.app.services.cleanup import ExpirySweeper
from src.app.services.queue import TaskManager


class TestTTLcleanup:
    """Test TTL cleanup functionality."""

    @pytest.fixture
    async def task_manager(self):
        """Create a task manager for testing."""
        manager = TaskManager(max_queue_size=10)
        yield manager
        await manager.shutdown()

    @pytest.fixture
    async def expiry_sweeper(self, task_manager):
        """Create an expiry sweeper for testing."""
        sweeper = ExpirySweeper(task_manager, cleanup_interval=0.1)
        await sweeper.start()
        yield sweeper
        await sweeper.stop()

    @pytest.mark.asyncio
    async def test_expiry_sweeper_start_stop(self, task_manager):
        """Test expiry sweeper start and stop."""
        sweeper = ExpirySweeper(task_manager, cleanup_interval=1.0)

        assert not sweeper.is_running()

        await sweeper.start()
        assert sweeper.is_running()

        await sweeper.stop()
        assert not sweeper.is_running()

    @pytest.mark.asyncio
    async def test_manual_cleanup(self, task_manager):
        """Test manual cleanup of expired tasks."""
        sweeper = ExpirySweeper(task_manager)

        # Create tasks
        normal_task = await task_manager.submit_task(
            task_id="tsk_normal",
            function="zh2en",
            input_text="normal input",
        )

        expired_task = await task_manager.submit_task(
            task_id="tsk_expired",
            function="zh2en",
            input_text="expired input",
        )

        # Manually set expiration time in the past for expired task
        # We need to access the internal storage to avoid auto-cleanup
        async with task_manager._lock:
            expired_task_record = task_manager._tasks[expired_task.task_id]
            expired_task_record.expires_at = datetime.utcnow() - timedelta(seconds=1)

        # Verify both tasks exist in internal storage
        async with task_manager._lock:
            assert "tsk_normal" in task_manager._tasks
            assert "tsk_expired" in task_manager._tasks

        # Perform cleanup
        cleaned_count = await sweeper.cleanup_once()
        assert cleaned_count == 1

        # Verify expired task is gone, normal task remains
        with pytest.raises(Exception):  # Should be NotFoundError
            await task_manager.get_task(expired_task.task_id)

        # Normal task should still exist
        normal_retrieved = await task_manager.get_task(normal_task.task_id)
        assert normal_retrieved.task_id == normal_task.task_id

    @pytest.mark.asyncio
    async def test_automatic_cleanup(self, task_manager):
        """Test automatic cleanup of expired tasks."""
        # Create sweeper with very short interval
        sweeper = ExpirySweeper(task_manager, cleanup_interval=0.05)

        # Create tasks and set some as expired
        expired_tasks = []
        for i in range(3):
            task = await task_manager.submit_task(
                task_id=f"tsk_auto_expired_{i}",
                function="zh2en",
                input_text=f"test input {i}",
            )

            # Set half as expired
            if i % 2 == 0:
                task.expires_at = datetime.utcnow() - timedelta(seconds=1)
                await task_manager.update_task(task.task_id, expires_at=task.expires_at)
                expired_tasks.append(task.task_id)

        # Start sweeper
        await sweeper.start()

        try:
            # Wait for cleanup to occur
            await asyncio.sleep(0.1)

            # Verify expired tasks are gone
            for task_id in expired_tasks:
                with pytest.raises(Exception):  # Should be NotFoundError
                    await task_manager.get_task(task_id)

            # Verify non-expired tasks still exist
            info = await task_manager.get_queue_info()
            assert info["total_tasks"] == 1  # Only non-expired tasks remain

        finally:
            await sweeper.stop()

    @pytest.mark.asyncio
    async def test_cleanup_stats(self, task_manager):
        """Test cleanup statistics."""
        sweeper = ExpirySweeper(task_manager, cleanup_interval=1.0)

        # Create and expire some tasks
        for i in range(2):
            task = await task_manager.submit_task(
                task_id=f"tsk_stats_{i}",
                function="zh2en",
                input_text=f"test input {i}",
            )
            task.expires_at = datetime.utcnow() - timedelta(seconds=1)
            await task_manager.update_task(task.task_id, expires_at=task.expires_at)

        # Get stats before cleanup
        stats = await sweeper.get_cleanup_stats()
        assert stats["running"] is False  # Not started yet
        assert stats["cleanup_interval"] == 1.0

        # Start sweeper
        await sweeper.start()

        try:
            # Get stats while running
            stats = await sweeper.get_cleanup_stats()
            assert stats["running"] is True
            assert "queue_stats" in stats

        finally:
            await sweeper.stop()

        # Get stats after stopping
        stats = await sweeper.get_cleanup_stats()
        assert stats["running"] is False

    @pytest.mark.asyncio
    async def test_cleanup_callback(self, task_manager):
        """Test cleanup callback functionality."""
        cleanup_calls = []

        def cleanup_callback(count):
            cleanup_calls.append(count)

        sweeper = ExpirySweeper(task_manager, cleanup_interval=0.1, cleanup_callback=cleanup_callback)

        # Create and expire a task
        task = await task_manager.submit_task(
            task_id="tsk_callback",
            function="zh2en",
            input_text="test input",
        )
        task.expires_at = datetime.utcnow() - timedelta(seconds=1)
        await task_manager.update_task(task.task_id, expires_at=task.expires_at)

        # Start sweeper
        await sweeper.start()

        try:
            # Wait for cleanup and callback
            await asyncio.sleep(0.2)

            # Verify callback was called
            assert len(cleanup_calls) >= 1
            assert cleanup_calls[0] == 1  # Cleaned up 1 task

        finally:
            await sweeper.stop()

    @pytest.mark.asyncio
    async def test_non_expired_tasks_not_cleaned(self, task_manager):
        """Test that non-expired tasks are not cleaned up."""
        sweeper = ExpirySweeper(task_manager, cleanup_interval=0.1)

        # Create tasks with future expiration
        task_ids = []
        for i in range(3):
            task = await task_manager.submit_task(
                task_id=f"tsk_future_{i}",
                function="zh2en",
                input_text=f"test input {i}",
            )
            task_ids.append(task.task_id)
            # Default expiration is 10 minutes in the future

        # Start sweeper
        await sweeper.start()

        try:
            # Wait for cleanup cycle
            await asyncio.sleep(0.2)

            # Verify all tasks still exist
            for task_id in task_ids:
                task = await task_manager.get_task(task_id)
                assert task.task_id == task_id
                assert not task.is_expired()

        finally:
            await sweeper.stop()