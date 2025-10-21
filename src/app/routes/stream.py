"""Stream router for Server-Sent Events."""

import asyncio
import json
from typing import Annotated, AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..schemas.requests import StreamSubscribeRequest
from ..schemas.errors import NotFoundError, ConflictError, BadRequestError
from ..services import TaskManager
from ..utils.ids import generate_request_id

router = APIRouter(tags=["stream"])


async def get_task_manager(request: Request) -> TaskManager:
    """Dependency to get task manager from app state."""
    if not hasattr(request.app.state, "task_manager"):
        raise HTTPException(status_code=500, detail="Task manager not initialized")
    return request.app.state.task_manager


async def generate_task_stream(
    task_id: str,
    task_manager: TaskManager,
    request_id: str
) -> AsyncGenerator[str, None]:
    """
    Generate Server-Sent Events for a task.

    Yields SSE formatted strings with task status updates and results.
    """
    try:
        # Check if task exists
        task_record = await task_manager.get_task(task_id)
        if not task_record:
            yield f"event: error\ndata: {json.dumps({'code': 'NotFound', 'message': 'Task not found or expired'})}\n\n"
            return

        # If task is already completed, send final result
        if task_record.status in ["succeeded", "failed"]:
            if task_record.status == "succeeded":
                yield f"event: completed\ndata: {json.dumps({'result': task_record.result, 'status': 'succeeded'})}\n\n"
            else:
                yield f"event: error\ndata: {json.dumps({'code': task_record.error.error_code, 'message': task_record.error.error_message})}\n\n"
            return

        # If task is pending, wait for it to start
        if task_record.status == "pending":
            yield "event: status\ndata: {\"status\": \"pending\", \"message\": \"Waiting to start\"}\n\n"

            # Wait for task to start running
            while True:
                task = await task_manager.get_task(task_id)
                if not task:  # Task expired while waiting
                    yield f"event: error\ndata: {json.dumps({'code': 'NotFound', 'message': 'Task expired while waiting'})}\n\n"
                    return
                if task.status == "running":
                    yield "event: status\ndata: {\"status\": \"running\", \"message\": \"Processing\"}\n\n"
                    break
                elif task.status in ["succeeded", "failed"]:
                    # Task completed without running state
                    if task.status == "succeeded":
                        yield f"event: completed\ndata: {json.dumps({'result': task.result, 'status': 'succeeded'})}\n\n"
                    else:
                        yield f"event: error\ndata: {json.dumps({'code': task.error.error_code, 'message': task.error.error_message})}\n\n"
                    return
                await asyncio.sleep(0.5)

        # If task is running, stream results
        if task_record.status == "running":
            yield "event: status\ndata: {\"status\": \"running\", \"message\": \"Processing\"}\n\n"

            # Monitor task completion
            while True:
                task = await task_manager.get_task(task_id)
                if not task:  # Task expired
                    yield f"event: error\ndata: {json.dumps({'code': 'NotFound', 'message': 'Task expired during processing'})}\n\n"
                    return
                if task.status == "succeeded":
                    yield f"event: completed\ndata: {json.dumps({'result': task.result, 'status': 'succeeded'})}\n\n"
                    break
                elif task.status == "failed":
                    yield f"event: error\ndata: {json.dumps({'code': task.error.error_code, 'message': task.error.error_message})}\n\n"
                    break
                await asyncio.sleep(0.5)

        # Send final done signal
        yield "event: done\ndata: \n\n"

    except asyncio.CancelledError:
        # Client disconnected
        yield "event: cancelled\ndata: {\"message\": \"Stream cancelled by client\"}\n\n"
    except Exception as e:
        import structlog
        logger = structlog.get_logger(__name__)
        logger.error(
            "Stream generation error",
            request_id=request_id,
            task_id=task_id,
            error=str(e),
            exc_info=True
        )
        yield f"event: error\ndata: {json.dumps({'code': 'InternalError', 'message': 'Internal streaming error'})}\n\n"


@router.post(
    "/stream",
    summary="Subscribe to task results stream"
)
async def subscribe_stream(
    request: Request,
    stream_request: StreamSubscribeRequest,
    task_manager: Annotated[TaskManager, Depends(get_task_manager)] = ...,
):
    """
    Subscribe to Server-Sent Events stream for task results.

    Args:
        stream_request: Stream subscription request with task ID
        task_manager: Task manager instance

    Returns:
        EventSourceResponse with SSE events

    Raises:
        400: Invalid task ID format
        404: Task not found
        409: Task already completed (no stream available)
    """
    try:
        request_id = getattr(request.state, "request_id", generate_request_id())
        task_id = stream_request.taskId

        # Check if task exists
        task_record = await task_manager.get_task(task_id)
        if not task_record:
            raise NotFoundError(f"Task not found or expired: {task_id}")

        # If task is already completed, return conflict
        if task_record.status in ["succeeded", "failed"]:
            raise ConflictError(f"Task already completed: {task_record.status}")

        # Create SSE response using StreamingResponse
        return StreamingResponse(
            generate_task_stream(task_id, task_manager, request_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # Disable nginx buffering
                "X-Request-Id": request_id,
            }
        )

    except (NotFoundError, ConflictError, BadRequestError):
        # Re-raise our custom errors
        raise
    except Exception as e:
        import structlog
        logger = structlog.get_logger(__name__)
        logger.error(
            "Failed to create stream",
            request_id=request_id,
            task_id=stream_request.taskId,
            error=str(e),
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="Internal server error")