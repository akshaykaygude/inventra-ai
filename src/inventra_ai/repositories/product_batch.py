"""Batch persistence, expiry queries and candidate ordering."""

from datetime import date
from uuid import UUID

from sqlalchemy import Date, case, exists, func, literal, null, select
from sqlalchemy.orm import Session, aliased

from inventra_ai.models import ExpiryPolicy, Product, ProductBatch, SupplierProduct
from inventra_ai.models.expiry_policy import DEFAULT_CRITICAL_DAYS, DEFAULT_NEAR_DAYS
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.repositories.procurement import filter_equal, search
from inventra_ai.schemas.product_batch import BatchCriteria, BatchFilters, ExpiryStatus

SORT_COLUMNS = {
    "batch_number": ProductBatch.batch_number,
    "expiry_date": ProductBatch.expiry_date,
    "manufacturing_date": ProductBatch.manufacturing_date,
    "created_at": ProductBatch.created_at,
    "updated_at": ProductBatch.updated_at,
    "lifecycle_status": ProductBatch.lifecycle_status,
}


def create(session: Session, batch: ProductBatch) -> None:
    session.add(batch)


def get(session: Session, batch_id: UUID, *, lock: bool = False) -> ProductBatch | None:
    return session.get(
        ProductBatch, batch_id, with_for_update=lock, populate_existing=lock
    )


def by_number(
    session: Session, product_id: UUID, batch_number: str
) -> ProductBatch | None:
    return session.scalar(
        select(ProductBatch).where(
            ProductBatch.product_id == product_id,
            ProductBatch.batch_number == batch_number,
        )
    )


def has_active(session: Session, product_id: UUID) -> bool:
    return bool(
        session.scalar(
            select(
                exists().where(
                    ProductBatch.product_id == product_id,
                    ProductBatch.lifecycle_status == BatchStatus.ACTIVE,
                )
            )
        )
    )


def has_missing_expiry(session: Session, product_id: UUID) -> bool:
    return bool(
        session.scalar(
            select(
                exists().where(
                    ProductBatch.product_id == product_id,
                    ProductBatch.expiry_date.is_(None),
                )
            )
        )
    )


def expiry_projection(as_of: date, override, global_policy):
    days = ProductBatch.expiry_date - literal(as_of, type_=Date())
    critical = func.coalesce(
        override.critical_expiry_days,
        global_policy.critical_expiry_days,
        DEFAULT_CRITICAL_DAYS,
    )
    near = func.coalesce(
        override.near_expiry_days,
        global_policy.near_expiry_days,
        DEFAULT_NEAR_DAYS,
    )
    classification = case(
        (ProductBatch.expiry_date.is_(None) & Product.requires_expiry_tracking, null()),
        (ProductBatch.expiry_date.is_(None), ExpiryStatus.NOT_APPLICABLE.value),
        (days < 0, ExpiryStatus.EXPIRED.value),
        (days <= critical, ExpiryStatus.CRITICAL.value),
        (days <= near, ExpiryStatus.NEAR_EXPIRY.value),
        else_=ExpiryStatus.VALID.value,
    )
    return classification, days


def fefo_order():
    return (
        ProductBatch.expiry_date,
        ProductBatch.manufacturing_date.asc().nulls_last(),
        ProductBatch.created_at,
        ProductBatch.id,
    )


def _filtered_query(
    as_of: date,
    filters: BatchCriteria,
    product_id: UUID | None = None,
    status: ExpiryStatus | None = None,
):
    override = aliased(ExpiryPolicy)
    global_policy = aliased(ExpiryPolicy)
    classification, days = expiry_projection(as_of, override, global_policy)
    query = (
        select(ProductBatch, classification.label("expiry_status"), days.label("days"))
        .join(Product, Product.id == ProductBatch.product_id)
        .outerjoin(override, override.product_id == ProductBatch.product_id)
        .outerjoin(global_policy, global_policy.product_id.is_(None))
    )
    if product_id is not None:
        query = query.where(ProductBatch.product_id == product_id)
    if filters.supplier_id is not None:
        query = query.join(
            SupplierProduct,
            SupplierProduct.id == ProductBatch.supplier_product_id,
        ).where(SupplierProduct.supplier_id == filters.supplier_id)
    query = filter_equal(
        query,
        filters,
        product_id=ProductBatch.product_id,
        supplier_product_id=ProductBatch.supplier_product_id,
        batch_number=ProductBatch.batch_number,
        lifecycle_status=ProductBatch.lifecycle_status,
    )
    query = search(
        query,
        filters.search,
        ProductBatch.batch_number,
        ProductBatch.supplier_batch_number,
        Product.sku,
        Product.name,
    )
    for column, lower, upper in (
        (ProductBatch.expiry_date, filters.expiry_date_from, filters.expiry_date_to),
        (
            ProductBatch.manufacturing_date,
            filters.manufacturing_date_from,
            filters.manufacturing_date_to,
        ),
    ):
        if lower is not None:
            query = query.where(column >= lower)
        if upper is not None:
            query = query.where(column <= upper)
    for filter_status in (status, filters.expiry_status):
        if filter_status is not None:
            query = query.where(classification == filter_status.value)
    return query


def list_batches(
    session: Session,
    as_of: date,
    filters: BatchFilters,
    *,
    product_id: UUID | None = None,
    status: ExpiryStatus | None = None,
):
    query = _filtered_query(as_of, filters, product_id, status)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    column = SORT_COLUMNS[filters.sort_by]
    order = column.desc() if filters.sort_order == "desc" else column.asc()
    rows = session.execute(
        query.order_by(order.nulls_last(), ProductBatch.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    ).all()
    return rows, total


def expiry_counts(session: Session, as_of: date, filters: BatchCriteria):
    rows = _filtered_query(as_of, filters).subquery()
    keys = (rows.c.expiry_status, rows.c.lifecycle_status)
    return session.execute(select(*keys, func.count()).group_by(*keys)).all()


def fefo_candidates(session: Session, product_id: UUID, as_of: date, limit: int):
    query = _filtered_query(as_of, BatchCriteria(), product_id)
    return session.execute(
        query.where(
            Product.is_active,
            ProductBatch.lifecycle_status == BatchStatus.ACTIVE,
            ProductBatch.expiry_date >= as_of,
        )
        .order_by(*fefo_order())
        .limit(limit)
    ).all()
