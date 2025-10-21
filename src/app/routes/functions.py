"""Functions router."""

from fastapi import APIRouter, HTTPException, Request

from ..schemas.functions import get_supported_functions
from ..schemas.responses import FunctionsResponse, SuccessResponse
from ..utils.ids import generate_request_id

router = APIRouter(prefix="/v1", tags=["functions"])


@router.get("/functions", response_model=SuccessResponse[FunctionsResponse])
async def get_functions(request: Request):
    """Get supported functions."""
    try:
        # Get supported functions
        functions = get_supported_functions()

        # Build response
        response_data = FunctionsResponse(functions=[func.model_dump() for func in functions])

        return SuccessResponse(
            code="OK",
            message="success",
            data=response_data,
            requestId=getattr(request.state, "request_id", generate_request_id())
        )

    except Exception as e:
        # Log error and raise HTTP exception
        import structlog
        logger = structlog.get_logger(__name__)
        logger.error(
            "Failed to get functions",
            request_id=getattr(request.state, "request_id", "unknown"),
            error=str(e),
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="Internal server error")