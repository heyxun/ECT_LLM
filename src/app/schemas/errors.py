"""Error schemas and types for the API."""

from typing import Any

from pydantic import BaseModel, Field


class ErrorCode:
    """Error code constants."""

    # Client errors (4xx)
    BAD_REQUEST = "BadRequest"
    UNPROCESSABLE_ENTITY = "UnprocessableEntity"
    NOT_FOUND = "NotFound"
    CONFLICT = "Conflict"
    TOO_MANY_REQUESTS = "TooManyRequests"

    # Server errors (5xx)
    INTERNAL_ERROR = "InternalError"
    UPSTREAM_ERROR = "UpstreamError"


class ErrorDetails(BaseModel):
    """Error details field."""

    field: str | None = Field(default=None, description="Field that caused the error")
    limit: int | None = Field(default=None, description="Limit that was exceeded")
    reason: str | None = Field(default=None, description="Additional reason")


class ErrorResponse(BaseModel):
    """Standard error response."""

    code: str = Field(..., description="Error code")
    message: str = Field(..., description="Error message")
    details: dict[str, Any] | None = Field(default=None, description="Error details")
    requestId: str = Field(..., description="Request ID for tracing")


class AppError(Exception):
    """Base application error."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int,
        details: dict[str, Any] | None = None,
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class BadRequestError(AppError):
    """400 Bad Request error."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(
            code=ErrorCode.BAD_REQUEST,
            message=message,
            status_code=400,
            details=details,
        )


class NotFoundError(AppError):
    """404 Not Found error."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(
            code=ErrorCode.NOT_FOUND,
            message=message,
            status_code=404,
            details=details,
        )


class ConflictError(AppError):
    """409 Conflict error."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(
            code=ErrorCode.CONFLICT,
            message=message,
            status_code=409,
            details=details,
        )


class TooManyRequestsError(AppError):
    """429 Too Many Requests error."""

    def __init__(self, message: str = "Queue is full", details: dict[str, Any] | None = None):
        super().__init__(
            code=ErrorCode.TOO_MANY_REQUESTS,
            message=message,
            status_code=429,
            details=details,
        )


class InternalError(AppError):
    """500 Internal Server Error."""

    def __init__(self, message: str = "Internal server error", details: dict[str, Any] | None = None):
        super().__init__(
            code=ErrorCode.INTERNAL_ERROR,
            message=message,
            status_code=500,
            details=details,
        )


class UpstreamError(AppError):
    """502/503/504 Upstream service error."""

    def __init__(self, message: str = "Upstream service error", status_code: int = 502, details: dict[str, Any] | None = None):
        super().__init__(
            code=ErrorCode.UPSTREAM_ERROR,
            message=message,
            status_code=status_code,
            details=details,
        )