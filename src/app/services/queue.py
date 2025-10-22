"""Task queue and state management implementation."""

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any

import structlog

from ..config import settings
from ..models.task import TaskRecord, TaskStatus
from ..schemas.errors import ConflictError, NotFoundError, TooManyRequestsError
from ..utils.ids import generate_task_id

logger = structlog.get_logger(__name__)


class QueueStats:
    """Queue statistics tracking."""

    def __init__(self):
        """Initialize statistics."""
        self.total_submitted = 0
        self.total_completed = 0
        self.total_failed = 0
        self.total_expired = 0
        self._lock = asyncio.Lock()

    async def increment_submitted(self) -> None:
        """Increment submitted counter."""
        async with self._lock:
            self.total_submitted += 1

    async def increment_completed(self) -> None:
        """Increment completed counter."""
        async with self._lock:
            self.total_completed += 1

    async def increment_failed(self) -> None:
        """Increment failed counter."""
        async with self._lock:
            self.total_failed += 1

    async def increment_expired(self) -> None:
        """Increment expired counter."""
        async with self._lock:
            self.total_expired += 1

    async def get_stats(self) -> dict[str, int]:
        """Get current statistics."""
        async with self._lock:
            return {
                "total_submitted": self.total_submitted,
                "total_completed": self.total_completed,
                "total_failed": self.total_failed,
                "total_expired": self.total_expired,
            }


class TaskManager:
    """Task queue and state management."""

    def __init__(self, max_queue_size: int | None = None):
        """Initialize task manager.

        Args:
            max_queue_size: Maximum queue size, defaults to settings.queue_max
        """
        self.max_queue_size = max_queue_size or settings.queue_max
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=self.max_queue_size)
        self._tasks: dict[str, TaskRecord] = {}  # task_id -> TaskRecord
        self._lock = asyncio.Lock()
        self._stats = QueueStats()
        logger.info("TaskManager initialized", max_queue_size=self.max_queue_size)

    async def submit_task(
        self,
        function: str,
        input_text: str,
        options: dict[str, Any] | None = None,
        task_id: str | None = None,
    ) -> TaskRecord:
        """Submit a new task to the queue.

        Args:
            function: Function to execute
            input_text: Input text to process
            options: Function options
            task_id: Unique task identifier (auto-generated if not provided)

        Returns:
            Created task record

        Raises:
            ConflictError: If task ID already exists
            TooManyRequestsError: If queue is full
        """
        async with self._lock:
            # Auto-generate task ID if not provided
            if task_id is None:
                task_id = generate_task_id()
                # Ensure uniqueness by retrying if collision occurs (unlikely with ULID)
                while task_id in self._tasks:
                    task_id = generate_task_id()
            else:
                # Check for duplicate task ID if provided
                if task_id in self._tasks:
                    logger.warning("Duplicate task ID submission", task_id=task_id)
                    raise ConflictError(f"Task ID {task_id} already exists")

            # Check queue capacity
            if self._queue.full():
                logger.warning("Queue full, rejecting task", task_id=task_id, queue_size=self.max_queue_size)
                raise TooManyRequestsError("Queue is full")

            # Create task record
            task = TaskRecord(
                task_id=task_id,
                function=function,
                input=input_text,
                options=options,
                status=TaskStatus.PENDING,
            )

            # Store task and add to queue
            self._tasks[task_id] = task
            await self._queue.put(task_id)
            await self._stats.increment_submitted()

            logger.info(
                "Task submitted successfully",
                task_id=task_id,
                function=function,
                queue_size=self._queue.qsize(),
            )

            return task

    async def get_next_task(self) -> str | None:
        """Get next task ID from queue.

        Returns:
            Task ID or None if queue is empty
        """
        try:
            task_id = await self._queue.get()
            logger.debug("Task dequeued", task_id=task_id)
            return task_id
        except asyncio.CancelledError:
            logger.info("Queue get cancelled")
            return None

    def task_done(self) -> None:
        """Mark task as done in queue."""
        self._queue.task_done()
        logger.debug("Task marked as done in queue")

    async def get_task(self, task_id: str) -> TaskRecord:
        """Get task record by ID.

        Args:
            task_id: Task identifier

        Returns:
            Task record

        Raises:
            NotFoundError: If task not found or expired
        """
        async with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise NotFoundError(f"Task {task_id} not found")

            if task.is_expired():
                # Remove expired task and raise NotFoundError
                del self._tasks[task_id]
                await self._stats.increment_expired()
                logger.info("Expired task removed", task_id=task_id)
                raise NotFoundError(f"Task {task_id} not found or expired")

            return task

    async def update_task(self, task_id: str, **kwargs) -> TaskRecord:
        """Update task record.

        Args:
            task_id: Task identifier
            **kwargs: Fields to update

        Returns:
            Updated task record

        Raises:
            NotFoundError: If task not found
        """
        async with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise NotFoundError(f"Task {task_id} not found")

            # Update fields
            for key, value in kwargs.items():
                if hasattr(task, key):
                    setattr(task, key, value)

            task.updated_at = datetime.utcnow()
            return task

    async def transition_task(self, task_id: str, new_status: TaskStatus) -> TaskRecord:
        """Transition task to new status.

        Args:
            task_id: Task identifier
            new_status: New task status

        Returns:
            Updated task record

        Raises:
            NotFoundError: If task not found
        """
        async with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise NotFoundError(f"Task {task_id} not found")

            old_status = task.status
            task.transition_to(new_status)

            logger.info(
                "Task status transitioned",
                task_id=task_id,
                old_status=old_status,
                new_status=new_status,
            )

            # Update statistics
            if new_status == TaskStatus.SUCCEEDED:
                await self._stats.increment_completed()
            elif new_status == TaskStatus.FAILED:
                await self._stats.increment_failed()

            return task

    async def cleanup_expired_tasks(self) -> int:
        """Remove expired tasks from storage.

        Returns:
            Number of tasks removed
        """
        async with self._lock:
            expired_ids = [
                task_id for task_id, task in self._tasks.items()
                if task.is_expired()
            ]

            for task_id in expired_ids:
                del self._tasks[task_id]
                await self._stats.increment_expired()

            if expired_ids:
                logger.info("Expired tasks cleaned up", count=len(expired_ids))

            return len(expired_ids)

    async def get_queue_info(self) -> dict[str, Any]:
        """Get current queue information.

        Returns:
            Queue statistics
        """
        async with self._lock:
            # Count tasks by status
            status_counts = defaultdict(int)
            for task in self._tasks.values():
                status_counts[task.status.value] += 1

            stats = await self._stats.get_stats()

            return {
                "queue_size": self._queue.qsize(),
                "max_queue_size": self.max_queue_size,
                "task_counts": dict(status_counts),
                "total_tasks": len(self._tasks),
                "stats": stats,
            }

    def get_queue_size(self) -> int:
        """Get current queue size."""
        return self._queue.qsize()

    def get_max_queue_size(self) -> int:
        """Get maximum queue size."""
        return self.max_queue_size

    def is_queue_full(self) -> bool:
        """Check if queue is full."""
        return self._queue.full()

    async def start(self) -> None:
        """Start the task manager.

        This is a no-op for the current implementation but provides
        a lifecycle hook for future initialization logic.
        """
        logger.info("TaskManager starting")
        # Currently a no-op, but provides lifecycle hook
        logger.info("TaskManager started")

    async def stop(self) -> None:
        """Stop the task manager and clean up resources.

        This method gracefully shuts down the task manager.
        """
        logger.info("TaskManager stopping")
        await self.shutdown()
        logger.info("TaskManager stopped")

    async def shutdown(self) -> None:
        """Shutdown task manager and clean up resources."""
        logger.info("TaskManager shutting down")

        # Cancel all pending tasks in queue
        while not self._queue.empty():
            try:
                task_id = self._queue.get_nowait()
                self._queue.task_done()
                logger.info("Cancelled pending task during shutdown", task_id=task_id)
            except asyncio.QueueEmpty:
                break

        logger.info("TaskManager shutdown complete")