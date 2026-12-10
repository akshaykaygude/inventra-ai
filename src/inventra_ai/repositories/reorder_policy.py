"""Scoped manual reorder policy persistence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from inventra_ai.models import Product, ReorderPolicy, Warehouse
from inventra_ai.repositories.procurement import filter_equal, paginate, search
from inventra_ai.schemas.reorder_policy import ReorderPolicyFilters


def get(
    session: Session, policy_id: UUID, *, lock: bool = False
) -> ReorderPolicy | None:
    return session.get(
        ReorderPolicy, policy_id, with_for_update=lock, populate_existing=lock
    )


def exists_for_product(session: Session, product_id: UUID) -> bool:
    return bool(
        session.scalar(
            select(
                select(ReorderPolicy.id)
                .where(ReorderPolicy.product_id == product_id)
                .exists()
            )
        )
    )


def list_records(session: Session, filters: ReorderPolicyFilters):
    query = (
        select(ReorderPolicy)
        .join(Product, ReorderPolicy.product_id == Product.id)
        .join(Warehouse, ReorderPolicy.warehouse_id == Warehouse.id)
    )
    query = filter_equal(
        query,
        filters,
        product_id=ReorderPolicy.product_id,
        warehouse_id=ReorderPolicy.warehouse_id,
        is_active=ReorderPolicy.is_active,
    )
    query = search(
        query, filters.search, Product.sku, Product.name, Warehouse.code, Warehouse.name
    )
    return paginate(
        session,
        query,
        ReorderPolicy,
        filters,
        {
            "created_at": ReorderPolicy.created_at,
            "reorder_point": ReorderPolicy.reorder_point,
            "minimum_stock": ReorderPolicy.minimum_stock,
        },
    )
