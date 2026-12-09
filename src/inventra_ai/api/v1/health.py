"""Health endpoint for version 1 of the API."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from inventra_ai.db.session import DatabaseUnavailable, db_session

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Report that the application is responding."""
    return {"status": "healthy"}


@router.get("/health/ready", responses={503: {"description": "Database unavailable"}})
def readiness(request: Request) -> JSONResponse:
    """Check connectivity without exposing database failure details."""
    try:
        with db_session(request) as session:
            session.execute(text("SELECT 1"))
    except DatabaseUnavailable:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unavailable"},
        )
    return JSONResponse(content={"status": "ready", "database": "connected"})
