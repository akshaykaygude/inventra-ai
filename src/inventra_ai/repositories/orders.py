"""Shared SQL paths for purchase and sales order persistence."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from inventra_ai.models import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseOrder,
    PurchaseOrderEvent,
    PurchaseOrderItem,
    SalesDispatch,
    SalesDispatchItem,
    SalesOrder,
    SalesOrderEvent,
    SalesOrderItem,
)
from inventra_ai.repositories.procurement import filter_equal, paginate, search


@dataclass(frozen=True)
class OrderModels:
    header: type[PurchaseOrder] | type[SalesOrder]
    item: type[PurchaseOrderItem] | type[SalesOrderItem]
    event: type[PurchaseOrderEvent] | type[SalesOrderEvent]
    posting: type[GoodsReceipt] | type[SalesDispatch]
    posting_item: type[GoodsReceiptItem] | type[SalesDispatchItem]
    prefix: str
    party: str
    partial: str
    completed: str
    cumulative: str
    price: str
    expected: str
    posting_prefix: str
    actor: str

    @property
    def order_key(self) -> str:
        return f"{self.prefix}_order_id"

    @property
    def item_key(self) -> str:
        return f"{self.prefix}_order_item_id"

    @property
    def party_key(self) -> str:
        return f"{self.party}_id"

    @property
    def open_states(self) -> tuple[str, str]:
        return ("CONFIRMED", self.partial)


PURCHASE = OrderModels(
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderEvent,
    GoodsReceipt,
    GoodsReceiptItem,
    "purchase",
    "supplier",
    "PARTIALLY_RECEIVED",
    "RECEIVED",
    "received_quantity",
    "unit_purchase_price",
    "expected_delivery_date",
    "receipt",
    "received_by_admin_id",
)
SALES = OrderModels(
    SalesOrder,
    SalesOrderItem,
    SalesOrderEvent,
    SalesDispatch,
    SalesDispatchItem,
    "sales",
    "customer",
    "PARTIALLY_FULFILLED",
    "FULFILLED",
    "fulfilled_quantity",
    "unit_selling_price",
    "expected_dispatch_date",
    "dispatch",
    "dispatched_by_admin_id",
)


def get_order(session: Session, models: OrderModels, order_id: UUID, *, lock=False):
    return session.get(
        models.header, order_id, with_for_update=lock, populate_existing=lock
    )


def by_number(session: Session, models: OrderModels, number: str):
    return session.scalar(
        select(models.header).where(
            models.header.order_number == number.strip().upper()
        )
    )


def order_items(session: Session, models: OrderModels, order_id: UUID, *, lock=False):
    query = select(models.item).where(
        getattr(models.item, models.order_key) == order_id
    )
    query = query.order_by(models.item.product_id, models.item.id)
    return list(session.scalars(query.with_for_update() if lock else query))


def get_item(session: Session, models: OrderModels, order_id: UUID, item_id: UUID):
    return session.scalar(
        select(models.item)
        .where(
            getattr(models.item, models.order_key) == order_id,
            models.item.id == item_id,
        )
        .with_for_update()
    )


def list_orders(session: Session, models: OrderModels, filters, *, open_only=False):
    header = models.header
    query = select(header).options(selectinload(header.items))
    query = filter_equal(
        query,
        filters,
        warehouse_id=header.warehouse_id,
        status=header.status,
        currency=header.currency,
        **{models.party_key: getattr(header, models.party_key)},
    )
    if filters.product_id is not None:
        query = query.where(
            header.items.any(models.item.product_id == filters.product_id)
        )
    if filters.date_from is not None:
        query = query.where(header.order_date >= filters.date_from)
    if filters.date_to is not None:
        query = query.where(header.order_date <= filters.date_to)
    if open_only:
        query = query.where(header.status.in_(models.open_states))
    query = search(query, filters.search, header.order_number)
    return paginate(
        session,
        query,
        header,
        filters,
        {
            "created_at": header.created_at,
            "order_date": header.order_date,
            "order_number": header.order_number,
        },
    )


def list_events(session: Session, models: OrderModels, order_id: UUID, filters):
    event = models.event
    return paginate(
        session,
        select(event).where(event.order_id == order_id),
        event,
        filters,
        {"created_at": event.created_at},
    )


def get_posting(session: Session, models: OrderModels, posting_id: UUID):
    return session.get(models.posting, posting_id)


def list_postings(
    session: Session, models: OrderModels, filters, order_id: UUID | None
):
    header = models.posting
    order_key = getattr(header, models.order_key)
    number = getattr(header, f"{models.posting_prefix}_number")
    query = select(header).options(selectinload(header.items))
    query = filter_equal(query, filters, **{models.order_key: order_key})
    if order_id is not None:
        query = query.where(order_key == order_id)
    query = search(query, filters.search, number)
    return paginate(
        session,
        query,
        header,
        filters,
        {
            "created_at": header.created_at,
            "posted_on": header.posted_on,
        },
    )


def claim_posting(session: Session, models: OrderModels, values: dict):
    table = models.posting
    statement = (
        insert(table)
        .values(**values)
        .on_conflict_do_nothing(
            constraint=f"uq_{models.posting_prefix}_request",
        )
        .returning(table)
    )
    row = session.scalar(statement)
    if row is not None:
        return row, True
    return session.scalars(
        select(table).where(
            getattr(table, models.actor) == values[models.actor],
            table.idempotency_key == values["idempotency_key"],
        )
    ).one(), False


def has_open(
    session: Session,
    models: OrderModels,
    *,
    product_id=None,
    warehouse_id=None,
    party_id=None,
    mapping_id=None,
) -> bool:
    header, item = models.header, models.item
    query = select(header.id).where(header.status.in_(models.open_states))
    if warehouse_id is not None:
        query = query.where(header.warehouse_id == warehouse_id)
    if party_id is not None:
        query = query.where(getattr(header, models.party_key) == party_id)
    if product_id is not None:
        query = query.where(header.items.any(item.product_id == product_id))
    if mapping_id is not None:
        query = query.where(header.items.any(item.supplier_product_id == mapping_id))
    return bool(session.scalar(select(query.exists())))


def product_or_warehouse_has_open(session: Session, **scope) -> bool:
    return has_open(session, PURCHASE, **scope) or has_open(session, SALES, **scope)
