"""FastAPI application entry point."""

from fastapi import FastAPI

from inventra_ai.api.v1.router import router as v1_router


def create_app() -> FastAPI:
    """Create a FastAPI application with the versioned API routes."""
    application = FastAPI(title="Inventra AI", version="0.1.0")
    application.include_router(v1_router)
    return application


app = create_app()
