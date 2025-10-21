"""Main FastAPI application."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from configs.settings import settings
from src.app.middleware import LoggingMiddleware, RequestIDMiddleware
from src.app.routes.functions import router as functions_router
from src.app.services import ExpirySweeper, TaskManager, TaskWorker
from src.app.services.deepseek_client import close_deepseek_client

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
    task_manager: TaskManager | None = None
    task_worker: TaskWorker | None = None
    expiry_sweeper: ExpirySweeper | None = None

    try:
        # Startup
        logger.info("Application starting up", host=settings.host, port=settings.port)

        # Initialize task manager
        task_manager = TaskManager()
        app.state.task_manager = task_manager
        logger.info("TaskManager initialized", max_queue_size=task_manager.max_queue_size)

        # Initialize task worker
        task_worker = TaskWorker(task_manager)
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
            await task_manager.shutdown()
            logger.info("TaskManager shutdown")

        # Close DeepSeek client
        await close_deepseek_client()
        logger.info("DeepSeek client closed")

        logger.info("Application shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="ECT LLM API",
    description="FastAPI + Uvicorn 统一工程脚手架项目",
    version="1.0.0",
    lifespan=lifespan,
)

# Add custom middleware
app.add_middleware(LoggingMiddleware)
app.add_middleware(RequestIDMiddleware)

# Add routers
app.include_router(functions_router)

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
