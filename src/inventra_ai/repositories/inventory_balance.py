"""Inventory balances, eligibility and receipt provenance queries."""

from datetime import date
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from inventra_ai.models import (
    InventoryBalance,
    Product,
    ProductBatch,
    StockMovement,
    StockReceiptLayer,
    StorageBin,
    StorageZone,
    Warehouse,
)
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.repositories.product_batch import fefo_order

RESTRICTED_ZONES = frozenset({"QUARANTINE", "DAMAGED", "RETURNS"})


def inventory_scope(query):
    return (
        query.select_from(InventoryBalance)
        .join(Product, Product.id == InventoryBalance.product_id)
        .outerjoin(ProductBatch, ProductBatch.id == InventoryBalance.batch_id)
        .join(StorageBin, StorageBin.id == InventoryBalance.storage_bin_id)
        .join(StorageZone, StorageZone.id == StorageBin.zone_id)
        .join(Warehouse, Warehouse.id == StorageZone.warehouse_id)
    )


def eligible(as_of: date):
    return and_(
        Product.is_active,
        Warehouse.is_active,
        StorageZone.is_active,
        StorageBin.is_active,
        StorageZone.storage_type.not_in(RESTRICTED_ZONES),
        or_(
            and_(
                InventoryBalance.batch_id.is_(None), ~Product.requires_expiry_tracking
            ),
            and_(
                ProductBatch.lifecycle_status == BatchStatus.ACTIVE,
                or_(
                    ProductBatch.expiry_date >= as_of,
                    and_(
                        ProductBatch.expiry_date.is_(None),
                        ~Product.requires_expiry_tracking,
                    ),
                ),
            ),
        ),
    )


def eligible_quantity(as_of: date):
    return case((eligible(as_of), InventoryBalance.quantity_on_hand), else_=0)


def get(
    session: Session, balance_id: UUID, *, lock: bool = False
) -> InventoryBalance | None:
    return session.get(
        InventoryBalance, balance_id, with_for_update=lock, populate_existing=lock
    )


def by_scope(
    session: Session,
    product_id: UUID,
    batch_id: UUID | None,
    bin_id: UUID,
    *,
    create: bool = False,
) -> InventoryBalance | None:
    if create:
        session.execute(
            insert(InventoryBalance)
            .values(product_id=product_id, batch_id=batch_id, storage_bin_id=bin_id)
            .on_conflict_do_nothing(constraint="uq_inventory_balance_scope")
        )
    return session.scalar(
        select(InventoryBalance)
        .where(
            InventoryBalance.product_id == product_id,
            InventoryBalance.batch_id == batch_id,
            InventoryBalance.storage_bin_id == bin_id,
        )
        .with_for_update()
    )


def lineage(session: Session, bin_ids: set[UUID]):
    return session.execute(
        select(StorageBin.id, StorageZone.id, Warehouse.id)
        .join(StorageZone, StorageBin.zone_id == StorageZone.id)
        .join(Warehouse, StorageZone.warehouse_id == Warehouse.id)
        .where(StorageBin.id.in_(bin_ids))
    ).all()


def has_stock(
    session: Session,
    *,
    product_id: UUID | None = None,
    batch_id: UUID | None = None,
    bin_id: UUID | None = None,
    zone_id: UUID | None = None,
    warehouse_id: UUID | None = None,
    batchless: bool = False,
) -> bool:
    query = select(InventoryBalance.id).where(InventoryBalance.quantity_on_hand > 0)
    for column, value in (
        (InventoryBalance.product_id, product_id),
        (InventoryBalance.batch_id, batch_id),
        (InventoryBalance.storage_bin_id, bin_id),
    ):
        if value is not None:
            query = query.where(column == value)
    if warehouse_id is not None or zone_id is not None:
        query = query.join(StorageBin, StorageBin.id == InventoryBalance.storage_bin_id)
        if warehouse_id is not None:
            query = query.join(StorageZone, StorageZone.id == StorageBin.zone_id).where(
                StorageZone.warehouse_id == warehouse_id
            )
        if zone_id is not None:
            query = query.where(StorageBin.zone_id == zone_id)
    if batchless:
        query = query.where(InventoryBalance.batch_id.is_(None))
    return bool(session.scalar(select(query.exists())))


def receipt_layers(session: Session, balance_id: UUID):
    return session.scalars(
        select(StockReceiptLayer)
        .join(StockMovement, StockMovement.id == StockReceiptLayer.origin_movement_id)
        .where(
            StockReceiptLayer.balance_id == balance_id,
            StockReceiptLayer.quantity_remaining > 0,
        )
        .order_by(StockMovement.created_at, StockMovement.id)
        .with_for_update(of=StockReceiptLayer)
    )


def add_layer(session: Session, balance_id: UUID, origin_id: UUID, amount):
    statement = insert(StockReceiptLayer).values(
        balance_id=balance_id,
        origin_movement_id=origin_id,
        quantity_remaining=amount,
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=[
                StockReceiptLayer.balance_id,
                StockReceiptLayer.origin_movement_id,
            ],
            set_={"quantity_remaining": StockReceiptLayer.quantity_remaining + amount},
        )
    )


def allocation_rows(
    session: Session,
    product_id: UUID,
    warehouse_id: UUID,
    as_of: date,
    *,
    tracked: bool,
):
    query = (
        inventory_scope(
            select(
                InventoryBalance.id,
                InventoryBalance.batch_id,
                InventoryBalance.storage_bin_id,
                StockReceiptLayer.origin_movement_id,
                StockReceiptLayer.quantity_remaining,
            )
        )
        .join(StockReceiptLayer, StockReceiptLayer.balance_id == InventoryBalance.id)
        .join(StockMovement, StockMovement.id == StockReceiptLayer.origin_movement_id)
        .where(
            InventoryBalance.product_id == product_id,
            Warehouse.id == warehouse_id,
            eligible(as_of),
            InventoryBalance.quantity_on_hand > 0,
            StockReceiptLayer.quantity_remaining > 0,
        )
    )
    order = fefo_order() if tracked else ()
    return session.execute(
        query.order_by(
            *order,
            StockMovement.created_at,
            StockMovement.id,
            InventoryBalance.id,
        ).execution_options(yield_per=100)
    )


def ledger_differences(session: Session):
    ledger = (
        select(
            StockMovement.inventory_balance_id.label("balance_id"),
            func.sum(
                case(
                    (StockMovement.movement_direction == "IN", StockMovement.quantity),
                    else_=-StockMovement.quantity,
                )
            ).label("quantity"),
        )
        .group_by(StockMovement.inventory_balance_id)
        .subquery()
    )
    layers = (
        select(
            StockReceiptLayer.balance_id,
            func.sum(StockReceiptLayer.quantity_remaining).label("quantity"),
        )
        .group_by(StockReceiptLayer.balance_id)
        .subquery()
    )
    return session.scalars(
        select(InventoryBalance.id)
        .outerjoin(ledger, ledger.c.balance_id == InventoryBalance.id)
        .outerjoin(layers, layers.c.balance_id == InventoryBalance.id)
        .where(
            or_(
                InventoryBalance.quantity_on_hand
                != func.coalesce(ledger.c.quantity, 0),
                InventoryBalance.quantity_on_hand
                != func.coalesce(layers.c.quantity, 0),
            )
        )
    ).all()
