"""Database-side inventory reporting and deterministic pagination."""

from datetime import date
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from inventra_ai.models import (
    ExpiryPolicy,
    InventoryBalance,
    Product,
    ProductBatch,
    ReorderPolicy,
    Warehouse,
)
from inventra_ai.repositories.inventory_balance import (
    eligible,
    eligible_quantity,
    inventory_scope,
)
from inventra_ai.repositories.procurement import filter_equal, search
from inventra_ai.repositories.product_batch import expiry_projection
from inventra_ai.schemas.inventory import InventoryFilters, LowStockFilters
from inventra_ai.schemas.product_batch import ExpiryStatus


def _page(session, statement, filters, *tie_breakers):
    rows = statement.subquery()
    column = rows.c.get(filters.sort_by, rows.c.product_id)
    order = column.desc() if filters.sort_order == "desc" else column.asc()
    total = session.scalar(select(func.count()).select_from(rows)) or 0
    result = (
        session.execute(
            select(rows)
            .order_by(order, *(rows.c[key] for key in tie_breakers))
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        .mappings()
        .all()
    )
    return result, total


def _scope(statement, as_of: date, filters: InventoryFilters):
    query = filter_equal(
        inventory_scope(statement),
        filters,
        product_id=InventoryBalance.product_id,
        batch_id=InventoryBalance.batch_id,
        warehouse_id=Warehouse.id,
        storage_bin_id=InventoryBalance.storage_bin_id,
    )
    if filters.positive_only:
        query = query.where(InventoryBalance.quantity_on_hand > 0)
    if filters.eligible is not None:
        query = query.where((eligible_quantity(as_of) > 0).is_(filters.eligible))
    return search(
        query,
        filters.search,
        Product.sku,
        Product.name,
        ProductBatch.batch_number,
        Warehouse.code,
        Warehouse.name,
    )


def _balance_select(as_of: date):
    return select(
        *InventoryBalance.__table__.c,
        Warehouse.id.label("warehouse_id"),
        Product.unit_of_measure,
        eligible_quantity(as_of).label("eligible_quantity"),
    )


def balance(session: Session, key: UUID, as_of: date):
    return (
        session.execute(
            inventory_scope(_balance_select(as_of)).where(InventoryBalance.id == key)
        )
        .mappings()
        .one_or_none()
    )


def list_balances(session: Session, as_of: date, filters: InventoryFilters):
    return _page(session, _scope(_balance_select(as_of), as_of, filters), filters, "id")


def _aggregate(as_of: date):
    keys = (
        InventoryBalance.product_id,
        Warehouse.id.label("warehouse_id"),
        Product.unit_of_measure,
    )
    return select(
        *keys,
        func.sum(InventoryBalance.quantity_on_hand).label("physical_quantity"),
        func.sum(eligible_quantity(as_of)).label("eligible_quantity"),
        func.max(InventoryBalance.updated_at).label("updated_at"),
        func.sum(InventoryBalance.quantity_on_hand).label("quantity_on_hand"),
    ).group_by(*keys)


def summary(session: Session, as_of: date, filters: InventoryFilters):
    query = _scope(_aggregate(as_of), as_of, filters)
    return _page(session, query, filters, "product_id", "warehouse_id")


def expiry_exposure(session: Session, as_of: date, filters: InventoryFilters):
    override, global_policy = aliased(ExpiryPolicy), aliased(ExpiryPolicy)
    status, _ = expiry_projection(as_of, override, global_policy)
    query = (
        _scope(
            _aggregate(as_of).add_columns(
                InventoryBalance.batch_id,
                status.label("expiry_status"),
                func.sum(
                    InventoryBalance.quantity_on_hand - eligible_quantity(as_of)
                ).label("blocked_quantity"),
            ),
            as_of,
            filters,
        )
        .outerjoin(
            override,
            override.product_id == InventoryBalance.product_id,
        )
        .outerjoin(global_policy, global_policy.product_id.is_(None))
        .where(
            InventoryBalance.quantity_on_hand > 0,
            or_(
                status.in_(
                    [
                        ExpiryStatus.EXPIRED,
                        ExpiryStatus.CRITICAL,
                        ExpiryStatus.NEAR_EXPIRY,
                    ]
                ),
                ~func.coalesce(eligible(as_of), False),
            ),
        )
        .group_by(InventoryBalance.batch_id, status)
    )
    return _page(
        session,
        query,
        filters,
        "product_id",
        "warehouse_id",
        "batch_id",
        "expiry_status",
    )


def low_stock(session: Session, as_of: date, filters: LowStockFilters):
    # Apply thresholds to complete product and warehouse totals.
    source = InventoryFilters(
        product_id=filters.product_id, warehouse_id=filters.warehouse_id
    )
    totals = _scope(_aggregate(as_of), as_of, source).subquery()
    physical = func.coalesce(totals.c.physical_quantity, 0)
    available = func.coalesce(totals.c.eligible_quantity, 0)
    query = (
        select(
            ReorderPolicy.id.label("policy_id"),
            ReorderPolicy.product_id,
            ReorderPolicy.warehouse_id,
            Product.unit_of_measure,
            physical.label("physical_quantity"),
            available.label("eligible_quantity"),
            (available == 0).label("out_of_stock"),
            ReorderPolicy.minimum_stock,
            ReorderPolicy.reorder_point,
            ReorderPolicy.maximum_stock,
        )
        .join(Product, Product.id == ReorderPolicy.product_id)
        .join(
            Warehouse,
            Warehouse.id == ReorderPolicy.warehouse_id,
        )
        .outerjoin(
            totals,
            (totals.c.product_id == ReorderPolicy.product_id)
            & (totals.c.warehouse_id == ReorderPolicy.warehouse_id),
        )
        .where(
            ReorderPolicy.is_active,
            available <= ReorderPolicy.reorder_point,
        )
    )
    query = filter_equal(
        query,
        filters,
        product_id=ReorderPolicy.product_id,
        warehouse_id=ReorderPolicy.warehouse_id,
    )
    query = search(
        query, filters.search, Product.sku, Product.name, Warehouse.code, Warehouse.name
    )
    return _page(session, query, filters, "product_id", "warehouse_id")
