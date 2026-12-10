"""HTTP error mapping shared by catalog routes."""

from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Response
from fastapi.routing import APIRoute

from inventra_ai.db.session import DatabaseUnavailable
from inventra_ai.services.catalog import (
    CatalogConflict,
    CatalogNotFound,
    CatalogValidationError,
)
from inventra_ai.services.supplier import SupplierValidationError


class CatalogRoute(APIRoute):
    """Expose business errors while concealing database details."""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except CatalogNotFound as error:
                raise HTTPException(404, detail=str(error)) from None
            except CatalogConflict as error:
                raise HTTPException(409, detail=str(error)) from None
            except (CatalogValidationError, SupplierValidationError) as error:
                raise HTTPException(422, detail=str(error)) from None
            except DatabaseUnavailable:
                raise HTTPException(503, detail="Database unavailable") from None

        return handle
