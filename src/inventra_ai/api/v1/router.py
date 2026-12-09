"""Routes for version 1 of the API."""

from fastapi import APIRouter

from inventra_ai.api.v1.health import router as health_router

router = APIRouter(prefix="/api/v1")
router.include_router(health_router)
