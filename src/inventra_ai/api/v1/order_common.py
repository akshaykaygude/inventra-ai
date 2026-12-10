"""Private order-route validation and event paging."""

from typing import Literal

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError

from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.schemas.product_batch import BatchPage


class OrderRoute(CatalogRoute):
    """Avoid echoing submitted customer data in request validation errors."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError as error:
                detail = [
                    {"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
                    for item in error.errors()
                ]
                raise HTTPException(422, detail=detail) from None

        return handle


class EventFilters(BatchPage):
    sort_by: Literal["created_at"] = "created_at"
