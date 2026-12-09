"""Routes for version 1 of the API."""

from fastapi import APIRouter

from inventra_ai.api.v1.auth import router as auth_router
from inventra_ai.api.v1.health import router as health_router

router = APIRouter()
router.include_router(health_router)
router.include_router(auth_router)
