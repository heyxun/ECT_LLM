"""Stream router for Server-Sent Events."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..schemas.requests import StreamSubscribeRequest
from ..schemas.errors import NotFoundError, ConflictError, BadRequestError
from ..services import TaskManager
from ..services.streaming import StreamingService
from ..utils.ids import generate_request_id

router = APIRouter(tags=["stream"])


async def get_task_manager(request: Request) -> TaskManager:
    """Dependency to get task manager from app state."""
    if not hasattr(request.app.state, "task_manager"):
        raise HTTPException(status_code=500, detail="Task manager not initialized")
    return request.app.state.task_manager


async def get_streaming_service(request: Request) -> StreamingService:
    """Dependency to get streaming service with injected dependencies."""
    if not hasattr(request.app.state, "task_manager"):
        raise HTTPException(status_code=500, detail="Task manager not initialized")
    if not hasattr(request.app.state, "deepseek_client"):
        raise HTTPException(status_code=500, detail="DeepSeek client not initialized")

    return StreamingService(
        task_manager=request.app.state.task_manager,
        deepseek_client=request.app.state.deepseek_client
    )


@router.post(
    "/stream",
    summary="Subscribe to task results stream"
)
async def subscribe_stream(
    request: Request,
    stream_request: StreamSubscribeRequest,
    streaming_service: Annotated[StreamingService, Depends(get_streaming_service)] = ...,
):
    """
    Subscribe to Server-Sent Events stream for task results.

    This endpoint provides real-time streaming of task execution progress and results.
    It supports the following event types:
    - info: Status updates (waiting, running, completed)
    - data: Partial content chunks during function execution
    - done: Completion signal with final status
    - error: Error information if something goes wrong

    For completed tasks (succeeded/failed), the endpoint will return 200 and immediately
    stream the cached result or error events, followed by a final 'done' event.
    This allows clients to reconnect and retrieve final results even after completion.

    The connection sends a heartbeat every 15 seconds to keep it alive.
    If the client disconnects, the task will be marked as cancelled.

    Args:
        stream_request: Stream subscription request with task ID
        streaming_service: Streaming service instance with injected dependencies

    Returns:
        StreamingResponse with SSE events and proper headers

    Raises:
        400: Invalid task ID format
        404: Task not found
        500: Internal server error
    """
    import structlog
    logger = structlog.get_logger(__name__)

    try:
        request_id = getattr(request.state, "request_id", generate_request_id())
        task_id = stream_request.taskId

        logger.info("Stream subscription requested", task_id=task_id, request_id=request_id)

        # Check if task exists by accessing task manager through the streaming service
        task_record = await streaming_service.task_manager.get_task(task_id)
        if not task_record:
            raise NotFoundError(f"Task not found or expired: {task_id}")

        # If task is already completed, allow streaming of cached results
        # The streaming service will handle sending the final result

        # Create SSE response using the streaming service
        return StreamingResponse(
            streaming_service.create_task_stream(task_id, request_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # Disable nginx buffering
                "X-Request-Id": request_id,
                "Access-Control-Allow-Origin": "*",  # Enable CORS for SSE
                "Access-Control-Allow-Headers": "Cache-Control",
            }
        )

    except (NotFoundError, ConflictError, BadRequestError):
        # Re-raise our custom errors
        raise
    except Exception as e:
        logger.error(
            "Failed to create stream",
            request_id=request_id,
            task_id=stream_request.taskId,
            error=str(e),
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="Internal server error")