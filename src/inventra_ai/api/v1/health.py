"""Health endpoint for version 1 of the API."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Report that the application is responding."""
    return {"status": "healthy"}
