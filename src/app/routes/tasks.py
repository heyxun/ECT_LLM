"""Tasks router for task submission and management."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.responses import JSONResponse

from ..schemas.functions import get_supported_functions
from ..schemas.requests import TaskSubmitRequest
from ..schemas.responses import AcceptedResponse, AcceptedData, SuccessResponse
from ..schemas.errors import ConflictError, NotFoundError, TooManyRequestsError, BadRequestError
from ..services import TaskManager
from ..utils.ids import generate_request_id, validate_ulid

router = APIRouter(tags=["tasks"])


async def get_task_manager(request: Request) -> TaskManager:
    """Dependency to get task manager from app state."""
    if not hasattr(request.app.state, "task_manager"):
        raise HTTPException(status_code=500, detail="Task manager not initialized")
    return request.app.state.task_manager


@router.post(
    "/tasks/{function_id}/{task_id}",
    response_model=AcceptedResponse,
    status_code=202,
    summary="Submit a new task"
)
async def submit_task(
    request: Request,
    function_id: str = Path(..., description="Function ID to execute"),
    task_id: str = Path(..., description="Unique task ID"),
    task_request: TaskSubmitRequest = ...,
    task_manager: Annotated[TaskManager, Depends(get_task_manager)] = ...,
):
    """
    Submit a new task for execution.

    Args:
        function_id: The function to execute (zh2en, en2zh, summarize)
        task_id: Unique task identifier (tsk_ + ULID)
        task_request: Task input and options
        task_manager: Task manager instance

    Returns:
        Accepted response with task ID and status

    Raises:
        400: Invalid function ID or task ID format
        404: Function not supported
        409: Task ID already exists
        429: Queue is full
    """
    try:
        # Get request ID for tracing
        request_id = getattr(request.state, "request_id", generate_request_id())

        # Check if function is supported
        supported_functions = get_supported_functions()
        function_ids = [func.id for func in supported_functions]

        if function_id not in function_ids:
            raise NotFoundError(f"Function not supported: {function_id}")

        # Validate task ID format
        if not task_id.startswith("tsk_"):
            raise BadRequestError(f"Invalid task ID format: {task_id}")

        ulid_part = task_id[4:]
        try:
            validate_ulid(ulid_part)
        except ValueError as e:
            raise BadRequestError(f"Invalid task ID: {e}")

        # Validate options for summarize function
        if function_id != "summarize" and task_request.options is not None:
            raise BadRequestError(f"Options not supported for function: {function_id}")

        # Submit task to manager
        task_record = await task_manager.submit_task(
            function=function_id,
            input_text=task_request.input,
            options=task_request.options or {},
            task_id=task_id  # Use provided task_id from path
        )

        # Return accepted response
        return AcceptedResponse(
            data=AcceptedData(
                taskId=task_id,
                status="pending",
                ttlSeconds=600  # 10 minutes TTL
            ),
            requestId=request_id
        )

    except (ConflictError, NotFoundError, TooManyRequestsError, BadRequestError):
        # Re-raise our custom errors
        raise
    except Exception as e:
        import structlog
        logger = structlog.get_logger(__name__)
        logger.error(
            "Failed to submit task",
            request_id=request_id,
            function_id=function_id,
            task_id=task_id,
            error=str(e),
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="Internal server error")
