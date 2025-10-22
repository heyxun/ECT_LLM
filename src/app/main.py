"""Main FastAPI application."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from configs.settings import settings
from src.app.middleware import LoggingMiddleware, RequestIDMiddleware
from src.app.routes import api_router
from src.app.schemas.errors import AppError
from src.app.services import ExpirySweeper, TaskManager, TaskWorker
from src.app.services.deepseek_client import DeepSeekClient

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Global service instances
    deepseek_client: DeepSeekClient | None = None
    task_manager: TaskManager | None = None
    task_worker: TaskWorker | None = None
    expiry_sweeper: ExpirySweeper | None = None

    try:
        # Startup
        logger.info("Application starting up", host=settings.host, port=settings.port)

        # Initialize DeepSeek client
        deepseek_client = DeepSeekClient()
        app.state.deepseek_client = deepseek_client
        logger.info("DeepSeek client initialized", base_url=deepseek_client.base_url)

        # Initialize task manager
        task_manager = TaskManager()
        await task_manager.start()
        app.state.task_manager = task_manager
        logger.info("TaskManager initialized and started", max_queue_size=task_manager.max_queue_size)

        # Initialize task worker with DeepSeek client
        task_worker = TaskWorker(task_manager, deepseek_client=deepseek_client)
        await task_worker.start()
        app.state.task_worker = task_worker
        logger.info("TaskWorker started", workers=task_worker.max_workers)

        # Initialize expiry sweeper
        expiry_sweeper = ExpirySweeper(task_manager, cleanup_interval=60.0)
        await expiry_sweeper.start()
        app.state.expiry_sweeper = expiry_sweeper
        logger.info("ExpirySweeper started")

        yield

    finally:
        # Shutdown
        logger.info("Application shutting down")

        # Stop services in reverse order
        if expiry_sweeper:
            await expiry_sweeper.stop()
            logger.info("ExpirySweeper stopped")

        if task_worker:
            await task_worker.stop()
            logger.info("TaskWorker stopped")

        if task_manager:
            await task_manager.stop()
            logger.info("TaskManager stopped")

        if deepseek_client:
            await deepseek_client.close()
            logger.info("DeepSeek client closed")

        logger.info("Application shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="ECT LLM API",
    description="FastAPI + Uvicorn 统一工程脚手架项目",
    version="1.0.0",
    lifespan=lifespan,
)

# Add exception handlers
@app.exception_handler(AppError)
async def app_error_handler(request, exc: AppError):
    """Handle custom application errors."""
    from src.app.schemas.errors import ErrorResponse

    request_id = getattr(request.state, "request_id", "unknown")

    logger.error(
        "Application error",
        request_id=request_id,
        error_code=exc.code,
        error_message=exc.message,
        status_code=exc.status_code,
        details=exc.details,
        path=str(request.url),
        method=request.method
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            code=exc.code,
            message=exc.message,
            details=exc.details,
            requestId=request_id
        ).model_dump()
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Convert request validation errors to standardized UnprocessableEntity responses."""
    from src.app.schemas.errors import ErrorResponse, ErrorCode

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

    logger.warning(
        "Request validation error",
        request_id=request_id,
        errors=serializable_errors,
        body=exc.body,
        path=str(request.url),
        method=request.method,
    )

    return JSONResponse(
        status_code=422,
        content=ErrorResponse(
            code=ErrorCode.UNPROCESSABLE_ENTITY,
            message="Invalid request parameters",
            details={"errors": serializable_errors},
            requestId=request_id,
        ).model_dump()
    )

# Add custom middleware
app.add_middleware(LoggingMiddleware)
app.add_middleware(RequestIDMiddleware)

# Add routers
app.include_router(api_router)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "ect-llm-api"}


@app.get("/", tags=["root"])
async def root():
    """Root endpoint."""
    return {
        "message": "ECT LLM API is running",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.app.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
        log_level=settings.log_level.lower(),
    )
