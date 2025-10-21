"""Routes package initialization."""

from fastapi import APIRouter

from .functions import router as functions_router
from .tasks import router as tasks_router
from .stream import router as stream_router

# Create main API router with version prefix
api_router = APIRouter(prefix="/v1")

# Include sub-routers
api_router.include_router(functions_router)
api_router.include_router(tasks_router)
api_router.include_router(stream_router)

# Export routers for individual use
__all__ = ["api_router", "functions_router", "tasks_router", "stream_router"]
