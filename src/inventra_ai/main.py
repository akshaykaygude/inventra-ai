"""FastAPI application entry point."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from inventra_ai.api.auth import configure_auth_openapi
from inventra_ai.api.v1.router import router as v1_router
from inventra_ai.core.config import Settings, get_settings
from inventra_ai.db.session import create_db_engine, create_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create a FastAPI application with the versioned API routes."""
    if settings is None:
        settings = get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine = create_db_engine(settings) if settings.database_url else None
        application.state.db_session_factory = (
            create_session_factory(engine) if engine is not None else None
        )
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.include_router(v1_router, prefix=settings.api_v1_prefix)
    configure_auth_openapi(application, settings.api_v1_prefix)
    if os.getenv("INVENTRA_METRICS") == "1":
        from inventra_ai.telemetry import instrument

        instrument(application)
    return application


app = create_app()
