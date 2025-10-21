"""Custom middleware for the application."""

import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from .utils.ids import generate_request_id

logger = structlog.get_logger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Middleware to add/generate X-Request-Id header for request tracing."""

    async def dispatch(self, request: Request, call_next):
        """Process request and add/generate request ID."""
        # Check if request ID exists in headers
        request_id = request.headers.get("X-Request-Id")

        if not request_id:
            # Generate new request ID with req_ prefix
            request_id = generate_request_id()

        # Add request ID to request state for use in endpoints
        request.state.request_id = request_id

        # Process request
        response = await call_next(request)

        # Add request ID to response headers
        response.headers["X-Request-Id"] = request_id

        return response


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for structured request/response logging."""

    async def dispatch(self, request: Request, call_next):
        """Log request and response information."""
        request_id = getattr(request.state, "request_id", "unknown")

        # Log request
        logger.info(
            "Request started",
            request_id=request_id,
            method=request.method,
            url=str(request.url),
            client_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("User-Agent"),
        )

        try:
            # Process request
            response = await call_next(request)

            # Log response
            logger.info(
                "Request completed",
                request_id=request_id,
                status_code=response.status_code,
            )

            return response

        except Exception as e:
            # Log error
            logger.error(
                "Request failed",
                request_id=request_id,
                error=str(e),
                exc_info=True,
            )
            raise
