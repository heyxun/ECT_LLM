"""TTL cleanup service for expired tasks."""

import asyncio
from collections.abc import Callable
from typing import Any

import structlog

from .queue import TaskManager

logger = structlog.get_logger(__name__)


class ExpirySweeper:
    """Background service for cleaning up expired tasks."""

    def __init__(
        self,
        task_manager: TaskManager,
        cleanup_interval: float = 60.0,
        cleanup_callback: Callable[[int], None] | None = None,
    ):
        """Initialize expiry sweeper.

        Args:
            task_manager: Task manager instance
            cleanup_interval: Cleanup interval in seconds (default: 60s)
            cleanup_callback: Optional callback for cleanup statistics
        """
        self.task_manager = task_manager
        self.cleanup_interval = cleanup_interval
        self.cleanup_callback = cleanup_callback
        self._task: asyncio.Task | None = None
        self._shutdown_event = asyncio.Event()
        logger.info("ExpirySweeper initialized", interval=cleanup_interval)

    async def start(self) -> None:
        """Start the cleanup service."""
        if self._task and not self._task.done():
            logger.warning("ExpirySweeper already running")
            return

        logger.info("Starting expiry sweeper")
        self._shutdown_event.clear()
        self._task = asyncio.create_task(self._cleanup_loop())
        logger.info("Expiry sweeper started")

    async def stop(self) -> None:
        """Stop the cleanup service."""
        if not self._task or self._task.done():
            logger.info("Expiry sweeper not running")
            return

        logger.info("Stopping expiry sweeper")
        self._shutdown_event.set()

        # Wait for the current cleanup cycle to finish
        try:
            await asyncio.wait_for(self._task, timeout=5.0)
        except TimeoutError:
            logger.warning("Expiry sweeper shutdown timeout, cancelling task")
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        self._task = None
        logger.info("Expiry sweeper stopped")

    async def _cleanup_loop(self) -> None:
        """Main cleanup loop."""
        logger.info("Cleanup loop started")

        while not self._shutdown_event.is_set():
            try:
                # Wait for shutdown event or cleanup interval
                try:
                    await asyncio.wait_for(
                        self._shutdown_event.wait(),
                        timeout=self.cleanup_interval,
                    )
                    break  # Shutdown event was set
                except TimeoutError:
                    pass  # Normal cleanup interval

                # Perform cleanup
                await self._perform_cleanup()

            except asyncio.CancelledError:
                logger.info("Cleanup loop cancelled")
                break
            except Exception as e:
                logger.error(
                    "Cleanup loop encountered error",
                    error=str(e),
                    exc_info=True,
                )
                # Continue running even if cleanup fails

        logger.info("Cleanup loop stopped")

    async def _perform_cleanup(self) -> None:
        """Perform one cleanup cycle."""
        try:
            cleaned_count = await self.task_manager.cleanup_expired_tasks()

            if cleaned_count > 0:
                logger.info(
                    "Cleanup completed",
                    cleaned_tasks=cleaned_count,
                    interval=self.cleanup_interval,
                )

            # Call cleanup callback if provided
            if self.cleanup_callback:
                try:
                    self.cleanup_callback(cleaned_count)
                except Exception as e:
                    logger.error(
                        "Cleanup callback failed",
                        error=str(e),
                        exc_info=True,
                    )

        except Exception as e:
            logger.error(
                "Cleanup failed",
                error=str(e),
                exc_info=True,
            )

    async def cleanup_once(self) -> int:
        """Perform cleanup immediately (synchronous).

        Returns:
            Number of tasks cleaned up
        """
        logger.info("Manual cleanup triggered")
        return await self.task_manager.cleanup_expired_tasks()

    def is_running(self) -> bool:
        """Check if cleanup service is running.

        Returns:
            True if running, False otherwise
        """
        return self._task is not None and not self._task.done()

    async def get_cleanup_stats(self) -> dict[str, Any]:
        """Get cleanup service statistics.

        Returns:
            Cleanup statistics
        """
        queue_info = await self.task_manager.get_queue_info()

        return {
            "running": self.is_running(),
            "cleanup_interval": self.cleanup_interval,
            "queue_stats": queue_info,
        }