"""Pytest configuration and fixtures."""

import asyncio
from typing import AsyncGenerator

import pytest
from fastapi.testclient import TestClient

from src.app.main import app
from src.app.services import TaskManager


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def sync_client():
    """Create sync client for testing."""
    return TestClient(app)


@pytest.fixture
def test_app_with_task_manager():
    """Create test app with task manager initialized."""
    from fastapi import FastAPI, Request
    from fastapi.exceptions import RequestValidationError
    from src.app.routes import api_router
    from src.app.middleware import LoggingMiddleware, RequestIDMiddleware
    from src.app.schemas.errors import AppError, ErrorResponse, ErrorCode
    from fastapi.responses import JSONResponse

    # Create test app
    test_app = FastAPI()

    # Add exception handlers
    @test_app.exception_handler(AppError)
    async def app_error_handler(request, exc: AppError):
        """Handle custom application errors."""
        request_id = getattr(request.state, "request_id", "unknown")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "requestId": request_id
            }
        )

    @test_app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        """Convert request validation errors to standardized UnprocessableEntity responses."""
        request_id = getattr(request.state, "request_id", "unknown")

        # Process errors to make them JSON serializable
        serializable_errors = []
        for error in exc.errors():
            serializable_error = error.copy()
            # Remove non-serializable objects from ctx
            if 'ctx' in serializable_error and 'error' in serializable_error['ctx']:
                serializable_error['ctx'] = {
                    k: str(v) if k == 'error' else v
                    for k, v in serializable_error['ctx'].items()
                }
            serializable_errors.append(serializable_error)

        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                code=ErrorCode.UNPROCESSABLE_ENTITY,
                message="Invalid request parameters",
                details={"errors": serializable_errors},
                requestId=request_id,
            ).model_dump()
        )

    # Add middleware
    test_app.add_middleware(RequestIDMiddleware)
    test_app.add_middleware(LoggingMiddleware)

    # Add routes
    test_app.include_router(api_router)

    # Initialize task manager
    task_manager = TaskManager()
    # Note: We don't call start() here since this is a simple fixture for sync tests
    # For async tests that need full lifecycle, create separate fixtures
    test_app.state.task_manager = task_manager

    return test_app


@pytest.fixture
def client_with_task_manager(test_app_with_task_manager):
    """Create client with initialized task manager."""
    return TestClient(test_app_with_task_manager)