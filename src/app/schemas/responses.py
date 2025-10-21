"""Response schemas for the API."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Generic API response wrapper."""

    code: str = Field(..., description="Response code")
    message: str = Field(..., description="Response message")
    data: T | None = Field(default=None, description="Response data")
    requestId: str = Field(..., description="Request ID for tracing")


class FunctionsResponse(BaseModel):
    """Response for functions endpoint."""

    functions: list[dict[str, Any]] = Field(..., description="List of available functions")


class AcceptedData(BaseModel):
    """Data for accepted task response."""

    taskId: str = Field(..., description="Task ID")
    status: str = Field(..., description="Task status (pending)")
    ttlSeconds: int = Field(..., description="Time to live in seconds")


class AcceptedResponse(ApiResponse[AcceptedData]):
    """Response for task acceptance (202)."""

    code: str = Field(default="Accepted", description="Response code")
    message: str = Field(default="task accepted", description="Response message")
    data: AcceptedData = Field(..., description="Task acceptance data")


class SuccessResponse(ApiResponse[T]):
    """Success response with 200 status."""

    code: str = Field(default="OK", description="Response code")
    message: str = Field(default="success", description="Response message")


def build_response(
    code: str,
    message: str,
    data: T | None = None,
    request_id: str | None = None,
) -> ApiResponse[T]:
    """Build a standardized API response."""
    return ApiResponse(
        code=code,
        message=message,
        data=data,
        requestId=request_id or "",
    )