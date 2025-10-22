"""Streaming service for handling SSE connections and task flow."""

import asyncio
import json
from typing import AsyncGenerator, Optional

import structlog

from ..utils.ids import generate_request_id
from .queue import TaskManager
from .deepseek_client import DeepSeekClient
from .deepseek_executor import DeepSeekExecutor

logger = structlog.get_logger(__name__)


class StreamingService:
    """Service for managing streaming connections and task execution flow."""

    def __init__(self, task_manager: TaskManager, deepseek_client: DeepSeekClient | None = None):
        """
        Initialize streaming service.

        Args:
            task_manager: Task manager instance
            deepseek_client: DeepSeek client instance (optional, for dependency injection)
        """
        self.task_manager = task_manager
        self.deepseek_client = deepseek_client
        self._executor: DeepSeekExecutor | None = None

    def _send_sse_event(self, event_type: str, data: dict) -> str:
        """Format an SSE event string."""
        return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"

    def _send_sse_data(self, content: str) -> str:
        """Format an SSE data event with content."""
        return self._send_sse_event("data", {"content": content})

    def _send_sse_heartbeat(self) -> str:
        """Format an SSE heartbeat."""
        return ": keep-alive\n\n"

    async def create_task_stream(
        self,
        task_id: str,
        request_id: str
    ) -> AsyncGenerator[str, None]:
        """
        Create a streaming connection for a task.

        This method generates SSE formatted strings for StreamingResponse.

        Args:
            task_id: The task ID to stream
            request_id: Request ID for logging

        Yields:
            SSE formatted strings
        """
        try:
            # Check if task exists
            task_record = await self.task_manager.get_task(task_id)
            if not task_record:
                yield self._send_sse_event("error", {
                    "code": "NotFound",
                    "message": "Task not found or expired"
                })
                return

            logger.info("Starting task stream", task_id=task_id, request_id=request_id, status=task_record.status)

            # Handle task based on current status
            if task_record.status == "pending":
                yield self._send_sse_event("info", {
                    "status": "waiting",
                    "message": "Task queued, waiting to start"
                })
                async for chunk in self._handle_pending_task_stream(task_id):
                    yield chunk
            elif task_record.status == "running":
                yield self._send_sse_event("info", {
                    "status": "running",
                    "message": "Task is currently running"
                })
                async for chunk in self._handle_running_task_stream(task_id):
                    yield chunk
            elif task_record.status in ["succeeded", "failed"]:
                async for chunk in self._handle_completed_task_stream(task_id):
                    yield chunk
            else:
                yield self._send_sse_event("error", {
                    "code": "InvalidState",
                    "message": f"Task has invalid status: {task_record.status}"
                })

        except asyncio.CancelledError:
            logger.info("Stream cancelled by client", task_id=task_id, request_id=request_id)
            yield self._send_sse_event("error", {
                "code": "Cancelled",
                "message": "Stream cancelled by client"
            })
            await self._handle_cancellation(task_id)
        except Exception as e:
            logger.error("Stream error occurred", task_id=task_id, request_id=request_id, error=str(e), exc_info=True)
            yield self._send_sse_event("error", {
                "code": "InternalError",
                "message": "Internal streaming error",
                "details": str(e)
            })

    async def _handle_pending_task_stream(self, task_id: str) -> AsyncGenerator[str, None]:
        """Handle a pending task and wait for it to start."""
        while True:
            task = await self.task_manager.get_task(task_id)
            if not task:
                yield self._send_sse_event("error", {
                    "code": "NotFound",
                    "message": "Task expired while waiting"
                })
                return

            if task.status == "running":
                yield self._send_sse_event("info", {
                    "status": "running",
                    "message": "Task started processing"
                })
                async for chunk in self._handle_running_task_stream(task_id):
                    yield chunk
                return
            elif task.status in ["succeeded", "failed"]:
                async for chunk in self._handle_completed_task_stream(task_id):
                    yield chunk
                return

            await asyncio.sleep(0.5)

    async def _handle_running_task_stream(self, task_id: str) -> AsyncGenerator[str, None]:
        """Handle a running task by streaming its output."""
        task = await self.task_manager.get_task(task_id)
        if not task:
            yield self._send_sse_event("error", {
                "code": "NotFound",
                "message": "Task not found"
            })
            return

        try:
            # Extract function parameters from task input
            function_name = task.function
            input_text = task.input
            options = task.options or {}

            logger.info("Starting function execution stream", task_id=task_id, function=function_name)

            # Stream the function execution
            try:
                executor = self._get_executor()
                async for chunk in executor.execute_function_stream(function_name, input_text, options):
                    yield self._send_sse_data(chunk)

                # Send completion event
                yield self._send_sse_event("done", {"status": "completed"})

                logger.info("Function execution stream completed", task_id=task_id)

            except Exception as exec_error:
                logger.error("Function execution stream failed", task_id=task_id, error=str(exec_error), exc_info=True)

                # 发送错误事件
                yield self._send_sse_event("error", {
                    "code": "ExecutionError",
                    "message": "Function execution failed",
                    "details": str(exec_error)
                })

                # 不要再次尝试更新任务状态，因为这可能导致 Future 状态冲突
                return

        except Exception as e:
            logger.error("Stream handling failed", task_id=task_id, error=str(e), exc_info=True)

            # Send error without updating task state to avoid conflicts
            yield self._send_sse_event("error", {
                "code": "InternalError",
                "message": "Internal streaming error",
                "details": str(e)
            })

    async def _handle_completed_task_stream(self, task_id: str) -> AsyncGenerator[str, None]:
        """Handle a completed task by sending its final result."""
        task = await self.task_manager.get_task(task_id)
        if not task:
            yield self._send_sse_event("error", {
                "code": "NotFound",
                "message": "Task not found"
            })
            return

        if task.status == "succeeded":
            yield self._send_sse_event("info", {
                "status": "completed",
                "result": task.result
            })
            yield self._send_sse_event("done", {"status": "completed"})
        else:  # failed
            yield self._send_sse_event("error", {
                "code": task.error.code if task.error else "UnknownError",
                "message": task.error.message if task.error else "Task failed"
            })
            yield self._send_sse_event("done", {"status": "failed"})

    def _get_executor(self) -> DeepSeekExecutor:
        """Get DeepSeek executor instance, creating one if needed."""
        if self._executor is None:
            if self.deepseek_client is None:
                raise RuntimeError("DeepSeek client not available for StreamingService")
            self._executor = DeepSeekExecutor(self.deepseek_client)
        return self._executor

    async def _handle_cancellation(self, task_id: str) -> None:
        """Handle client disconnection by cancelling the task."""
        try:
            await self.task_manager.update_task_status(
                task_id,
                "failed",
                error_code="Cancelled",
                error_message="Cancelled by client"
            )
            logger.info("Task cancelled due to client disconnection", task_id=task_id)
        except Exception as e:
            logger.error("Failed to handle cancellation", task_id=task_id, error=str(e))


# Note: This module now provides the StreamingService class for dependency injection.
# Global singleton pattern has been removed in favor of explicit dependency management.