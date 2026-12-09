"""OAuth2 password login and the protected Admin profile."""

from collections.abc import Awaitable, Callable
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict

from inventra_ai.api.auth import auth_unavailable, require_active_admin, unauthorized
from inventra_ai.core.security import AuthenticationUnavailable, require_signing_key
from inventra_ai.db.session import DatabaseUnavailable, db_session
from inventra_ai.models import Admin
from inventra_ai.services.auth import InvalidCredentials, authenticate_admin


class AccessToken(BaseModel):
    """OAuth2 bearer token response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"


class AdminProfile(BaseModel):
    """Public fields for the authenticated administrator."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    is_active: bool


class AuthError(BaseModel):
    """A generic authentication error."""

    detail: str


class AuthRoute(APIRoute):
    """Prevent validation errors from echoing submitted credentials."""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(
                    422, detail="Invalid authentication request"
                ) from None

        return handle


router = APIRouter(prefix="/auth", tags=["authentication"], route_class=AuthRoute)


@router.post(
    "/login",
    responses={
        401: {"model": AuthError, "description": "Invalid credentials"},
        422: {"model": AuthError, "description": "Invalid authentication request"},
        503: {"model": AuthError, "description": "Authentication unavailable"},
    },
)
def login(
    request: Request,
    response: Response,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> AccessToken:
    """Exchange Admin credentials for a short-lived bearer token."""
    settings = request.app.state.settings
    try:
        require_signing_key(settings)
        with db_session(request) as session:
            token = authenticate_admin(session, form.username, form.password, settings)
    except InvalidCredentials:
        raise unauthorized("Invalid credentials") from None
    except (AuthenticationUnavailable, DatabaseUnavailable):
        raise auth_unavailable() from None
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return AccessToken(access_token=token)


@router.get(
    "/me",
    responses={
        401: {"model": AuthError, "description": "Invalid access token"},
        403: {"model": AuthError, "description": "Access denied"},
        503: {"model": AuthError, "description": "Authentication unavailable"},
    },
)
def me(
    response: Response, admin: Annotated[Admin, Depends(require_active_admin)]
) -> AdminProfile:
    """Return the authenticated Admin's safe profile fields."""
    response.headers["Cache-Control"] = "no-store"
    return AdminProfile.model_validate(admin)
