"""Append and query posted stock movements."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from inventra_ai.models import StockMovement
from inventra_ai.repositories.procurement import filter_equal, paginate
from inventra_ai.schemas.stock_transaction import MovementFilters


def append(session: Session, movement: StockMovement) -> None:
    session.add(movement)


def exists_for_product(session: Session, product_id: UUID) -> bool:
    return bool(
        session.scalar(
            select(
                select(StockMovement.id)
                .where(StockMovement.product_id == product_id)
                .exists()
            )
        )
    )


def list_records(
    session: Session,
    filters: MovementFilters,
    transaction_id: UUID | None = None,
):
    query = filter_equal(
        select(StockMovement),
        filters,
        product_id=StockMovement.product_id,
        batch_id=StockMovement.batch_id,
        storage_bin_id=StockMovement.storage_bin_id,
        movement_direction=StockMovement.movement_direction,
        transaction_id=StockMovement.transaction_id,
    )
    if transaction_id is not None:
        query = query.where(StockMovement.transaction_id == transaction_id)
    return paginate(
        session,
        query,
        StockMovement,
        filters,
        {
            "created_at": StockMovement.created_at,
            "quantity": StockMovement.quantity,
            "position": StockMovement.position,
        },
    )
