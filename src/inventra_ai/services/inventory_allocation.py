"""Read-only FEFO and receipt-based FIFO planning."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Product
from inventra_ai.repositories import inventory_balance as repository
from inventra_ai.repositories.supplier_product import FRACTIONAL_UNITS
from inventra_ai.schemas.inventory import AllocationLine, AllocationPreviewResponse
from inventra_ai.schemas.stock_transaction import AllocationPreviewRequest
from inventra_ai.services.catalog import CatalogConflict, CatalogValidationError
from inventra_ai.services.product import get_product
from inventra_ai.services.warehouse import get_warehouse


def validate_unit(product: Product, *quantities: Decimal | None) -> None:
    if product.unit_of_measure not in FRACTIONAL_UNITS and any(
        quantity is not None and quantity != quantity.to_integral_value()
        for quantity in quantities
    ):
        raise CatalogValidationError("The product unit requires whole quantities")


def plan(
    session: Session,
    product: Product,
    warehouse_id: UUID,
    quantity: Decimal,
    as_of: date,
) -> list[AllocationLine]:
    remaining = quantity
    items = []
    with repository.allocation_rows(
        session,
        product.id,
        warehouse_id,
        as_of,
        tracked=product.requires_expiry_tracking,
    ) as rows:
        for balance_id, batch_id, bin_id, origin_id, available in rows:
            allocated = min(available, remaining)
            items.append(
                AllocationLine(
                    inventory_balance_id=balance_id,
                    batch_id=batch_id,
                    storage_bin_id=bin_id,
                    origin_movement_id=origin_id,
                    quantity=allocated,
                )
            )
            remaining -= allocated
            if not remaining:
                break
    return items


def preview(
    session: Session, data: AllocationPreviewRequest, as_of: date
) -> AllocationPreviewResponse:
    product = get_product(session, data.product_id)
    warehouse = get_warehouse(session, data.warehouse_id)
    if not product.is_active or not warehouse.is_active:
        raise CatalogConflict("Allocation requires an active product and warehouse")
    validate_unit(product, data.quantity)
    items = plan(session, product, warehouse.id, data.quantity, as_of)
    allocated = sum((item.quantity for item in items), Decimal("0"))
    return AllocationPreviewResponse(
        product_id=product.id,
        as_of_date=as_of,
        requested_quantity=data.quantity,
        allocated_quantity=allocated,
        sufficient=allocated == data.quantity,
        items=items,
    )
