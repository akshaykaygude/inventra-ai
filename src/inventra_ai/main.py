"""FastAPI application entry point."""

from fastapi import FastAPI

from inventra_ai.api.v1.router import router as v1_router
from inventra_ai.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create a FastAPI application with the versioned API routes."""
    if settings is None:
        settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
    )
    application.include_router(v1_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
