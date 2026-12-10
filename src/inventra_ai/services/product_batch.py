"""Product batch writes and audited lifecycle operations."""

from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.db.session import DatabaseUnavailable
from inventra_ai.models import BatchLifecycleEvent, Product, ProductBatch
from inventra_ai.models.batch_lifecycle_event import BatchEventType
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.repositories import (
    batch_lifecycle_event,
    inventory_balance,
    supplier_product,
)
from inventra_ai.repositories import product_batch as repository
from inventra_ai.repositories.procurement import update
from inventra_ai.schemas.product_batch import (
    BatchExpiryCorrection,
    BatchFilters,
    ExpiryStatus,
    PaginatedProductBatchResponse,
    ProductBatchCreate,
    ProductBatchResponse,
    ProductBatchUpdate,
)
from inventra_ai.services.catalog import (
    CatalogConflict,
    CatalogNotFound,
    CatalogValidationError,
    catalog_write,
)
from inventra_ai.services.expiry import classify_expiry, get_policy
from inventra_ai.services.product import get_product

TRANSITIONS = {
    BatchStatus.ACTIVE: frozenset(
        {
            BatchStatus.QUARANTINED,
            BatchStatus.RECALLED,
            BatchStatus.ARCHIVED,
        }
    ),
    BatchStatus.QUARANTINED: frozenset(
        {
            BatchStatus.ACTIVE,
            BatchStatus.RECALLED,
            BatchStatus.ARCHIVED,
        }
    ),
    BatchStatus.RECALLED: frozenset(),
    BatchStatus.ARCHIVED: frozenset(),
}


def require_batch(batch: ProductBatch | None) -> ProductBatch:
    if batch is None:
        raise CatalogNotFound("Batch not found")
    return batch


def get_batch(session: Session, batch_id: UUID) -> ProductBatch:
    return require_batch(repository.get(session, batch_id))


def _locked_batch(session: Session, batch_id: UUID) -> tuple[ProductBatch, Product]:
    # Catalog and mapping writes also lock the product before dependent rows.
    product_id = get_batch(session, batch_id).product_id
    product = get_product(session, product_id, lock=True)
    batch = require_batch(repository.get(session, batch_id, lock=True))
    return batch, product


def _validate_dates(
    product: Product, manufacturing: date | None, expiry: date | None
) -> None:
    if product.requires_expiry_tracking and expiry is None:
        raise CatalogValidationError("This product requires an expiry date")
    if manufacturing is not None and expiry is not None and manufacturing > expiry:
        raise CatalogValidationError("Manufacturing date must not exceed expiry date")


def _record_event(
    session: Session,
    batch: ProductBatch,
    admin_id: UUID,
    event_type: BatchEventType,
    reason: str,
    *,
    previous: BatchStatus | None = None,
    previous_expiry: date | None = None,
) -> None:
    batch_lifecycle_event.append(
        session,
        BatchLifecycleEvent(
            batch_id=batch.id,
            changed_by_admin_id=admin_id,
            event_type=event_type,
            reason=reason,
            previous_status=previous,
            new_status=batch.lifecycle_status,
            previous_expiry_date=previous_expiry,
            corrected_expiry_date=(
                batch.expiry_date
                if event_type == BatchEventType.EXPIRY_CORRECTION
                else None
            ),
        ),
    )


def batch_projection(
    batch: ProductBatch,
    as_of: date,
    status: ExpiryStatus | str | None,
    days: int | None,
) -> ProductBatchResponse:
    if status is None:
        raise DatabaseUnavailable("A tracked batch is missing its expiry date")
    return ProductBatchResponse(
        id=batch.id,
        product_id=batch.product_id,
        supplier_product_id=batch.supplier_product_id,
        batch_number=batch.batch_number,
        supplier_batch_number=batch.supplier_batch_number,
        manufacturing_date=batch.manufacturing_date,
        expiry_date=batch.expiry_date,
        notes=batch.notes,
        lifecycle_status=batch.lifecycle_status,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
        as_of_date=as_of,
        expiry_status=ExpiryStatus(status),
        days_until_expiry=days,
    )


def batch_response(
    session: Session, batch: ProductBatch, as_of: date
) -> ProductBatchResponse:
    policy = get_policy(session, batch.product_id)
    status, days = classify_expiry(
        batch.expiry_date,
        as_of,
        requires_tracking=batch.product.requires_expiry_tracking,
        near_days=policy.near_expiry_days,
        critical_days=policy.critical_expiry_days,
    )
    return batch_projection(batch, as_of, status, days)


def list_batches(
    session: Session,
    as_of: date,
    filters: BatchFilters,
    *,
    product_id: UUID | None = None,
    status: ExpiryStatus | None = None,
) -> PaginatedProductBatchResponse:
    if product_id is not None:
        get_product(session, product_id)
    rows, total = repository.list_batches(
        session,
        as_of,
        filters,
        product_id=product_id,
        status=status,
    )
    return PaginatedProductBatchResponse(
        as_of_date=as_of,
        total=total,
        page=filters.page,
        page_size=filters.page_size,
        total_pages=(total + filters.page_size - 1) // filters.page_size,
        items=[
            batch_projection(batch, as_of, expiry, days) for batch, expiry, days in rows
        ],
    )


def register_batch(
    session: Session, product_id: UUID, admin_id: UUID, data: ProductBatchCreate
) -> ProductBatch:
    """Register and audit a batch in the caller's transaction."""
    product = get_product(session, product_id, lock=True)
    if not product.is_active:
        raise CatalogConflict("An active batch requires an active product")
    if data.supplier_product_id is not None:
        mapping = supplier_product.get(session, data.supplier_product_id)
        if mapping is None:
            raise CatalogNotFound("Supplier product mapping not found")
        if mapping.product_id != product_id:
            raise CatalogValidationError("Supplier mapping belongs to another product")
        if not mapping.is_active:
            raise CatalogConflict("New batches require an active supplier mapping")
    _validate_dates(product, data.manufacturing_date, data.expiry_date)
    if repository.by_number(session, product_id, data.batch_number) is not None:
        raise CatalogConflict("A batch with this number already exists for the product")
    batch = ProductBatch(product_id=product_id, **data.model_dump())
    repository.create(session, batch)
    session.flush()
    _record_event(session, batch, admin_id, BatchEventType.CREATED, "Batch registered")
    session.flush()
    return batch


def create_batch(
    session: Session,
    product_id: UUID,
    admin_id: UUID,
    data: ProductBatchCreate,
    as_of: date,
) -> ProductBatchResponse:
    with catalog_write(session):
        batch = register_batch(session, product_id, admin_id, data)
        return batch_response(session, batch, as_of)


def update_batch(
    session: Session, batch_id: UUID, data: ProductBatchUpdate, as_of: date
) -> ProductBatchResponse:
    with catalog_write(session):
        batch, product = _locked_batch(session, batch_id)
        changes = data.model_dump(exclude_unset=True)
        _validate_dates(
            product,
            changes.get("manufacturing_date", batch.manufacturing_date),
            batch.expiry_date,
        )
        update(batch, changes)
        session.flush()
        return batch_response(session, batch, as_of)


def transition_batch(
    session: Session,
    batch_id: UUID,
    admin_id: UUID,
    target: BatchStatus,
    reason: str,
    as_of: date,
) -> ProductBatchResponse:
    with catalog_write(session):
        batch, product = _locked_batch(session, batch_id)
        previous = batch.lifecycle_status
        if target not in TRANSITIONS[previous]:
            raise CatalogConflict(
                f"Cannot change batch status from {previous} to {target}"
            )
        if target == BatchStatus.ARCHIVED and inventory_balance.has_stock(
            session, batch_id=batch_id
        ):
            raise CatalogConflict("Resolve physical stock before archiving this batch")
        if target == BatchStatus.ACTIVE:
            if not product.is_active:
                raise CatalogConflict("An active batch requires an active product")
            if batch.expiry_date is not None and batch.expiry_date < as_of:
                raise CatalogConflict("An expired batch cannot be released")
        batch.lifecycle_status = target
        _record_event(
            session,
            batch,
            admin_id,
            BatchEventType.TRANSITION,
            reason,
            previous=previous,
        )
        session.flush()
        return batch_response(session, batch, as_of)


def correct_expiry(
    session: Session,
    batch_id: UUID,
    admin_id: UUID,
    data: BatchExpiryCorrection,
    as_of: date,
) -> ProductBatchResponse:
    with catalog_write(session):
        batch, product = _locked_batch(session, batch_id)
        if not TRANSITIONS[batch.lifecycle_status]:
            raise CatalogConflict("Terminal batches cannot receive expiry corrections")
        if batch.expiry_date == data.expiry_date:
            raise CatalogConflict(
                "Corrected expiry date must differ from the stored date"
            )
        _validate_dates(product, batch.manufacturing_date, data.expiry_date)
        previous_expiry = batch.expiry_date
        batch.expiry_date = data.expiry_date
        _record_event(
            session,
            batch,
            admin_id,
            BatchEventType.EXPIRY_CORRECTION,
            data.reason,
            previous=batch.lifecycle_status,
            previous_expiry=previous_expiry,
        )
        session.flush()
        return batch_response(session, batch, as_of)
