"""Reusable dependencies for protected Admin routes."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer

from inventra_ai.core.security import (
    AuthenticationUnavailable,
    InvalidAccessToken,
    decode_access_token,
)
from inventra_ai.db.session import DatabaseUnavailable, db_session
from inventra_ai.models import Admin
from inventra_ai.services.auth import find_admin_by_id

_bearer = OAuth2PasswordBearer(
    tokenUrl="api/v1/auth/login", scheme_name="AdminBearer", auto_error=False
)


def unauthorized(detail: str = "Invalid access token") -> HTTPException:
    """Create a credential failure with a bearer challenge."""
    return HTTPException(
        status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"}
    )


def auth_unavailable() -> HTTPException:
    """Hide infrastructure errors behind a generic response."""
    return HTTPException(status_code=503, detail="Authentication unavailable")


def get_current_admin(
    request: Request, token: Annotated[str | None, Depends(_bearer)]
) -> Admin:
    """Authenticate the bearer token and load its current Admin."""
    if not token:
        raise unauthorized()
    try:
        admin_id = decode_access_token(token, request.app.state.settings)
        with db_session(request) as session:
            admin = find_admin_by_id(session, admin_id)
    except InvalidAccessToken:
        raise unauthorized() from None
    except (AuthenticationUnavailable, DatabaseUnavailable):
        raise auth_unavailable() from None
    if admin is None:
        raise unauthorized()
    return admin


def require_active_admin(admin: Annotated[Admin, Depends(get_current_admin)]) -> Admin:
    """Require an authenticated and active Admin for a protected operation."""
    if not admin.is_active:
        raise HTTPException(status_code=403, detail="Access denied")
    return admin


def configure_auth_openapi(app: FastAPI, api_prefix: str) -> None:
    """Set the OAuth2 token URL per app without mutating the shared dependency."""
    default_openapi = app.openapi

    def openapi() -> dict:
        schema = default_openapi()
        scheme = schema["components"]["securitySchemes"][_bearer.scheme_name]
        scheme["flows"]["password"]["tokenUrl"] = f"{api_prefix.lstrip('/')}/auth/login"
        return schema

    app.openapi = openapi
