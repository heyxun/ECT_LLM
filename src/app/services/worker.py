"""Task worker pool implementation."""

import asyncio
from collections.abc import Callable
from typing import Any

import structlog

from ..config import settings
from ..models.task import TaskRecord, TaskStatus
from .deepseek_client import DeepSeekClient
from .deepseek_executor import DeepSeekError, DeepSeekTimeoutError, DeepSeekExecutor
from .queue import TaskManager

logger = structlog.get_logger(__name__)


class TaskWorker:
    """Task worker pool for concurrent task execution."""

    def __init__(
        self,
        task_manager: TaskManager,
        deepseek_client: DeepSeekClient | None = None,
        executor: Callable[[str, str, dict[str, Any] | None], str] | None = None,
    ):
        """Initialize task worker.

        Args:
            task_manager: Task manager instance
            deepseek_client: DeepSeek client instance (optional, for dependency injection)
            executor: Task execution function (for testing/mock)
        """
        self.task_manager = task_manager
        self.deepseek_client = deepseek_client
        self.executor = executor or self._deepseek_executor
        self.worker_tasks: list[asyncio.Task] = []
        self.running_count = 0
        self.max_workers = settings.workers
        self.running_timeout = settings.timeout_seconds
        self._shutdown_event = asyncio.Event()
        self._stats_lock = asyncio.Lock()

        if deepseek_client:
            logger.info("TaskWorker initialized with dependency injection",
                       max_workers=self.max_workers, timeout=self.running_timeout)
        else:
            logger.info("TaskWorker initialized (will create executor lazily)",
                       max_workers=self.max_workers, timeout=self.running_timeout)

    async def start(self) -> None:
        """Start worker pool."""
        if self.worker_tasks:
            logger.warning("Worker pool already started")
            return

        logger.info("Starting worker pool", workers=self.max_workers)

        # Start worker tasks
        for i in range(self.max_workers):
            worker_task = asyncio.create_task(self._worker_loop(f"worker-{i}"))
            self.worker_tasks.append(worker_task)

        logger.info("Worker pool started successfully", active_workers=len(self.worker_tasks))

    async def stop(self) -> None:
        """Stop worker pool gracefully."""
        if not self.worker_tasks:
            logger.info("Worker pool not running")
            return

        logger.info("Stopping worker pool")
        self._shutdown_event.set()

        # Wait for all workers to finish their current tasks
        try:
            await asyncio.wait_for(
                asyncio.gather(*self.worker_tasks, return_exceptions=True),
                timeout=10.0,
            )
        except TimeoutError:
            logger.warning("Worker pool shutdown timeout, cancelling workers")
            for task in self.worker_tasks:
                if not task.done():
                    task.cancel()

            # Wait a bit more for cancellation
            await asyncio.gather(*self.worker_tasks, return_exceptions=True)

        self.worker_tasks.clear()
        logger.info("Worker pool stopped")

    async def _worker_loop(self, worker_name: str) -> None:
        """Main worker loop.

        Args:
            worker_name: Name of the worker for logging
        """
        logger.info("Worker started", worker=worker_name)

        while not self._shutdown_event.is_set():
            try:
                # Get next task from queue
                task_id = await self.task_manager.get_next_task()
                if task_id is None:
                    break

                # Increment running count
                async with self._stats_lock:
                    self.running_count += 1

                try:
                    # Execute task
                    await self._execute_task(task_id, worker_name)
                finally:
                    # Decrement running count and mark task as done
                    async with self._stats_lock:
                        self.running_count -= 1
                    self.task_manager.task_done()

            except asyncio.CancelledError:
                logger.info("Worker cancelled", worker=worker_name)
                break
            except Exception as e:
                logger.error(
                    "Worker encountered unexpected error",
                    worker=worker_name,
                    error=str(e),
                    exc_info=True,
                )
                # Continue processing other tasks

        logger.info("Worker stopped", worker=worker_name)

    async def _execute_task(self, task_id: str, worker_name: str) -> None:
        """Execute a single task.

        Args:
            task_id: Task identifier
            worker_name: Name of the worker executing the task
        """
        try:
            # Get task record
            task = await self.task_manager.get_task(task_id)

            logger.info(
                "Starting task execution",
                task_id=task_id,
                function=task.function,
                worker=worker_name,
            )

            # Transition to running
            await self.task_manager.transition_task(task_id, TaskStatus.RUNNING)

            # Execute task with timeout
            try:
                result = await asyncio.wait_for(
                    self._safe_execute(task),
                    timeout=self.running_timeout,
                )

                # Task succeeded
                await self.task_manager.transition_task(task_id, TaskStatus.SUCCEEDED)
                task.set_result(result)
                await self.task_manager.update_task(task_id, result=task.result, expires_at=task.expires_at)

                logger.info(
                    "Task completed successfully",
                    task_id=task_id,
                    function=task.function,
                    worker=worker_name,
                    result_length=len(result) if result else 0,
                )

            except TimeoutError:
                # Task timed out
                await self.task_manager.transition_task(task_id, TaskStatus.FAILED)
                task.set_error("Timeout", f"Task execution timed out after {self.running_timeout}s", {"timeout_seconds": self.running_timeout})
                await self.task_manager.update_task(task_id, error=task.error, expires_at=task.expires_at)

                logger.warning(
                    "Task execution timed out",
                    task_id=task_id,
                    function=task.function,
                    worker=worker_name,
                    timeout=self.running_timeout,
                )

            except DeepSeekTimeoutError as e:
                # DeepSeek API timeout
                await self.task_manager.transition_task(task_id, TaskStatus.FAILED)
                task.set_error("APITimeout", str(e), {"error_type": "deepseek_timeout"})
                await self.task_manager.update_task(task_id, error=task.error, expires_at=task.expires_at)

                logger.error(
                    "DeepSeek API timeout",
                    task_id=task_id,
                    function=task.function,
                    worker=worker_name,
                    error=str(e),
                )

            except DeepSeekError as e:
                # DeepSeek API error
                await self.task_manager.transition_task(task_id, TaskStatus.FAILED)
                task.set_error("APIError", str(e), {"error_type": "deepseek_api", "api_error_type": getattr(e, 'error_type', 'unknown')})
                await self.task_manager.update_task(task_id, error=task.error, expires_at=task.expires_at)

                logger.error(
                    "DeepSeek API error",
                    task_id=task_id,
                    function=task.function,
                    worker=worker_name,
                    error=str(e),
                    error_type=getattr(e, 'error_type', 'unknown'),
                )

            except Exception as e:
                # Task failed with exception
                await self.task_manager.transition_task(task_id, TaskStatus.FAILED)
                task.set_error("InternalError", str(e), {"exception_type": type(e).__name__})
                await self.task_manager.update_task(task_id, error=task.error, expires_at=task.expires_at)

                logger.error(
                    "Task execution failed",
                    task_id=task_id,
                    function=task.function,
                    worker=worker_name,
                    error=str(e),
                    exc_info=True,
                )

        except Exception as e:
            # Error getting or updating task
            logger.error(
                "Failed to execute task (system error)",
                task_id=task_id,
                worker=worker_name,
                error=str(e),
                exc_info=True,
            )

    async def _safe_execute(self, task: TaskRecord) -> str:
        """Safely execute task with error handling.

        Args:
            task: Task record to execute

        Returns:
            Task execution result
        """
        try:
            return await self.executor(task.function, task.input, task.options)
        except Exception as e:
            logger.error(
                "Task executor raised exception",
                task_id=task.task_id,
                function=task.function,
                error=str(e),
                exc_info=True,
            )
            raise

    def _get_executor(self) -> DeepSeekExecutor:
        """Get DeepSeek executor instance, creating one if needed."""
        if not hasattr(self, '_executor_instance'):
            if self.deepseek_client is None:
                raise RuntimeError("DeepSeek client not available for TaskWorker")
            self._executor_instance = DeepSeekExecutor(self.deepseek_client)
        return self._executor_instance

    async def _deepseek_executor(self, function: str, input_text: str, options: dict[str, Any] | None) -> str:
        """DeepSeek task executor.

        Args:
            function: Function to execute
            input_text: Input text
            options: Function options

        Returns:
            Execution result
        """
        executor = self._get_executor()
        return await executor.execute_function(function, input_text, options)

    @staticmethod
    async def _default_executor(function: str, input_text: str, options: dict[str, Any] | None) -> str:
        """Default task executor (placeholder for testing).

        Args:
            function: Function to execute
            input_text: Input text
            options: Function options

        Returns:
            Execution result
        """
        # This is a placeholder for testing without DeepSeek API
        await asyncio.sleep(0.1)  # Simulate some work

        if function == "zh2en":
            return f"[EN] {input_text}"
        elif function == "en2zh":
            return f"[中文] {input_text}"
        elif function == "summarize":
            length = options.get("length", "short") if options else "short"
            if length == "short":
                return f"Summary of: {input_text[:50]}..."
            elif length == "medium":
                return f"Medium summary: {input_text[:100]}..."
            else:  # long
                return f"Long summary: {input_text}"
        else:
            raise ValueError(f"Unknown function: {function}")

    async def get_worker_stats(self) -> dict[str, Any]:
        """Get worker pool statistics.

        Returns:
            Worker statistics
        """
        async with self._stats_lock:
            return {
                "max_workers": self.max_workers,
                "active_workers": len([t for t in self.worker_tasks if not t.done()]),
                "running_tasks": self.running_count,
                "shutdown_requested": self._shutdown_event.is_set(),
            }