"""Atomic idempotency claims and read-only stock header queries."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from inventra_ai.models import StockMovement, StockTransaction
from inventra_ai.models.stock_transaction import StockType
from inventra_ai.repositories.procurement import filter_equal, paginate, search
from inventra_ai.schemas.stock_transaction import StockRequest, TransactionFilters


def claim(
    session: Session,
    admin_id: UUID,
    kind: StockType,
    key: str,
    fingerprint: str,
    data: StockRequest,
) -> tuple[StockTransaction, bool]:
    transaction_id = uuid4()
    statement = (
        insert(StockTransaction)
        .values(
            id=transaction_id,
            transaction_number=f"ST-{transaction_id.hex.upper()}",
            transaction_type=kind,
            performed_by_admin_id=admin_id,
            idempotency_key=key,
            request_fingerprint=fingerprint,
            reason=data.reason,
            reference_type=data.reference_type,
            reference_number=data.reference_number,
        )
        .on_conflict_do_nothing(constraint="uq_stock_transaction_request")
        .returning(StockTransaction)
    )
    created = session.scalar(statement)
    if created is not None:
        return created, True
    operation = (
        "ADJUSTMENT"
        if kind in {StockType.ADJUSTMENT_IN, StockType.ADJUSTMENT_OUT}
        else kind
    )
    return session.scalars(
        select(StockTransaction).where(
            StockTransaction.performed_by_admin_id == admin_id,
            StockTransaction.operation == operation,
            StockTransaction.idempotency_key == key,
        )
    ).one(), False


def get(session: Session, transaction_id: UUID) -> StockTransaction | None:
    return session.get(StockTransaction, transaction_id)


def list_records(session: Session, filters: TransactionFilters):
    query = filter_equal(
        select(StockTransaction),
        filters,
        transaction_type=StockTransaction.transaction_type,
        performed_by_admin_id=StockTransaction.performed_by_admin_id,
    )
    if filters.product_id is not None:
        movements = select(StockMovement.id).where(
            StockMovement.transaction_id == StockTransaction.id,
            StockMovement.product_id == filters.product_id,
        )
        query = query.where(movements.exists())
    query = search(
        query,
        filters.search,
        StockTransaction.transaction_number,
        StockTransaction.reference_number,
        StockTransaction.reason,
    )
    return paginate(
        session,
        query,
        StockTransaction,
        filters,
        {
            "created_at": StockTransaction.created_at,
            "transaction_number": StockTransaction.transaction_number,
        },
    )
