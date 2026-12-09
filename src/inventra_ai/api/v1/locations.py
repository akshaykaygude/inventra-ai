"""HTTP validation mapping shared by warehouse location routes."""

from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Response

from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.services.location import LocationInvalid


class LocationRoute(CatalogRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except LocationInvalid as error:
                raise HTTPException(422, detail=str(error)) from None

        return handle
