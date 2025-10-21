"""Test basic queue functionality."""

import pytest

from src.app.models.task import TaskStatus
from src.app.schemas.errors import ConflictError, NotFoundError, TooManyRequestsError
from src.app.services.queue import TaskManager


class TestTaskManagerBasic:
    """Test basic task manager functionality."""

    @pytest.fixture
    async def task_manager(self):
        """Create a task manager for testing."""
        manager = TaskManager(max_queue_size=3)
        yield manager
        await manager.shutdown()

    @pytest.mark.asyncio
    async def test_submit_task_success(self, task_manager):
        """Test successful task submission."""
        task = await task_manager.submit_task(
            task_id="tsk_test123",
            function="zh2en",
            input_text="今天天气不错",
        )

        assert task.task_id == "tsk_test123"
        assert task.function == "zh2en"
        assert task.input == "今天天气不错"
        assert task.status == TaskStatus.PENDING
        assert task_manager.get_queue_size() == 1

    @pytest.mark.asyncio
    async def test_submit_duplicate_task_id(self, task_manager):
        """Test duplicate task ID submission."""
        await task_manager.submit_task(
            task_id="tsk_duplicate",
            function="zh2en",
            input_text="test input",
        )

        with pytest.raises(ConflictError, match="already exists"):
            await task_manager.submit_task(
                task_id="tsk_duplicate",
                function="en2zh",
                input_text="another input",
            )

    @pytest.mark.asyncio
    async def test_submit_queue_full(self, task_manager):
        """Test submission when queue is full."""
        # Fill the queue
        for i in range(3):
            await task_manager.submit_task(
                task_id=f"tsk_task{i}",
                function="zh2en",
                input_text=f"input {i}",
            )

        assert task_manager.is_queue_full()

        # Try to submit one more task
        with pytest.raises(TooManyRequestsError, match="Queue is full"):
            await task_manager.submit_task(
                task_id="tsk_extra",
                function="zh2en",
                input_text="extra input",
            )

    @pytest.mark.asyncio
    async def test_get_next_task(self, task_manager):
        """Test getting next task from queue."""
        task_id = "tsk_test456"
        await task_manager.submit_task(
            task_id=task_id,
            function="en2zh",
            input_text="test input",
        )

        next_task_id = await task_manager.get_next_task()
        assert next_task_id == task_id
        assert task_manager.get_queue_size() == 0

    @pytest.mark.asyncio
    async def test_get_task(self, task_manager):
        """Test retrieving task by ID."""
        task_id = "tsk_test789"
        original_task = await task_manager.submit_task(
            task_id=task_id,
            function="summarize",
            input_text="test input",
            options={"format": "bullets"},
        )

        retrieved_task = await task_manager.get_task(task_id)
        assert retrieved_task.task_id == original_task.task_id
        assert retrieved_task.function == original_task.function
        assert retrieved_task.input == original_task.input
        assert retrieved_task.options == original_task.options

    @pytest.mark.asyncio
    async def test_get_nonexistent_task(self, task_manager):
        """Test getting non-existent task."""
        with pytest.raises(NotFoundError, match="not found"):
            await task_manager.get_task("tsk_nonexistent")

    @pytest.mark.asyncio
    async def test_transition_task_status(self, task_manager):
        """Test task status transition."""
        task_id = "tsk_transition"
        await task_manager.submit_task(
            task_id=task_id,
            function="zh2en",
            input_text="test input",
        )

        # Transition to running
        task = await task_manager.transition_task(task_id, TaskStatus.RUNNING)
        assert task.status == TaskStatus.RUNNING
        assert task.started_at is not None

        # Transition to succeeded
        task = await task_manager.transition_task(task_id, TaskStatus.SUCCEEDED)
        assert task.status == TaskStatus.SUCCEEDED
        assert task.completed_at is not None

    @pytest.mark.asyncio
    async def test_queue_info(self, task_manager):
        """Test getting queue information."""
        # Submit some tasks
        for i in range(2):
            await task_manager.submit_task(
                task_id=f"tsk_info{i}",
                function="zh2en",
                input_text=f"input {i}",
            )

        info = await task_manager.get_queue_info()
        assert info["queue_size"] == 2
        assert info["max_queue_size"] == 3
        assert info["total_tasks"] == 2
        assert "pending" in info["task_counts"]
        assert info["task_counts"]["pending"] == 2

    @pytest.mark.asyncio
    async def test_task_done(self, task_manager):
        """Test marking task as done."""
        await task_manager.submit_task(
            task_id="tsk_done_test",
            function="zh2en",
            input_text="test input",
        )

        assert task_manager.get_queue_size() == 1

        task_id = await task_manager.get_next_task()
        assert task_manager.get_queue_size() == 0

        task_manager.task_done()
        # Queue size remains 0, but task is marked as done internally