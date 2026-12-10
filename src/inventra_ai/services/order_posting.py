"""Atomic goods receipt and sales dispatch through the existing stock engine."""

from datetime import date
from uuid import UUID, uuid4

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from inventra_ai.models.stock_transaction import StockType
from inventra_ai.repositories import orders as repository
from inventra_ai.repositories.inventory_balance import lineage
from inventra_ai.repositories.orders import PURCHASE, OrderModels
from inventra_ai.schemas.goods_receipt import GoodsReceiptResponse
from inventra_ai.schemas.sales_dispatch import SalesDispatchResponse
from inventra_ai.schemas.stock_transaction import StockInRequest, StockOutRequest
from inventra_ai.services.catalog import (
    CatalogConflict,
    CatalogNotFound,
    CatalogValidationError,
    catalog_write,
)
from inventra_ai.services.orders import (
    get_order,
    lock_party_and_warehouse,
    lock_products,
    record_event,
)
from inventra_ai.services.product_batch import get_batch, register_batch
from inventra_ai.services.stock_transaction import (
    post_in_transaction,
    request_fingerprint,
)


def posting_response(models, record):
    schema = GoodsReceiptResponse if models is PURCHASE else SalesDispatchResponse
    return schema.model_validate(record)


def require_posting(session, models, key):
    record = repository.get_posting(session, models, key)
    if record is None:
        raise CatalogNotFound("Posted document not found")
    return record


def _receipt_batch(session, item, line, admin_id):
    if line.new_batch is not None:
        data = line.new_batch
        if data.supplier_product_id not in (None, item.supplier_product_id):
            raise CatalogValidationError(
                "New batch mapping must match the purchase item"
            )
        data = data.model_copy(update={"supplier_product_id": item.supplier_product_id})
        return register_batch(session, item.product_id, admin_id, data).id
    if line.batch_id is not None:
        batch = get_batch(session, line.batch_id)
        if batch.product_id != item.product_id or batch.supplier_product_id not in (
            None,
            item.supplier_product_id,
        ):
            raise CatalogValidationError(
                "Batch product or supplier mapping does not match"
            )
    return line.batch_id


def _stock_request(session, models, order, item, line, admin_id, quantity):
    fields = {
        "product_id": item.product_id,
        "quantity": quantity,
        "reason": f"Posted {models.posting_prefix} for order {order.order_number}",
        "reference_type": "GOODS_RECEIPT" if models is PURCHASE else "SALES_DISPATCH",
        "reference_number": order.order_number,
    }
    if models is PURCHASE:
        fields.update(
            batch_id=_receipt_batch(session, item, line, admin_id),
            storage_bin_id=line.storage_bin_id,
        )
        return StockInRequest(**fields), StockType.STOCK_IN
    return StockOutRequest(
        **fields, warehouse_id=order.warehouse_id
    ), StockType.STOCK_OUT


def _apply(session, models, order, record, data, admin_id, as_of):
    if order.status not in models.open_states:
        raise CatalogConflict("The order is not open for posting")
    items = {
        item.id: item
        for item in repository.order_items(
            session,
            models,
            order.id,
            lock=True,
        )
    }
    keys = {getattr(line, models.item_key) for line in data.items}
    if not keys <= items.keys():
        raise CatalogValidationError("All posted items must belong to the order")
    lock_products(session, (items[key].product_id for key in keys))
    lock_party_and_warehouse(session, models, order)
    if models is PURCHASE:
        bins = {line.storage_bin_id for line in data.items}
        locations = lineage(session, bins)
        if len(locations) != len(bins):
            raise CatalogNotFound("Storage bin not found")
        if any(warehouse_id != order.warehouse_id for _, _, warehouse_id in locations):
            raise CatalogValidationError(
                "Receipt bins must belong to the order warehouse"
            )

    quantity_key = "received_quantity" if models is PURCHASE else "dispatched_quantity"
    header_key = "goods_receipt_id" if models is PURCHASE else "sales_dispatch_id"
    for position, line in enumerate(data.items, start=1):
        item = items[getattr(line, models.item_key)]
        quantity = getattr(line, quantity_key)
        cumulative = getattr(item, models.cumulative) + quantity
        if cumulative > item.ordered_quantity:
            raise CatalogConflict(
                "Posted quantity exceeds the remaining order quantity"
            )
        stock, kind = _stock_request(
            session, models, order, item, line, admin_id, quantity
        )
        # ASCII unit separator is excluded by the public Idempotency-Key contract.
        key = f"\x1forder:{record.id.hex}:{position}"
        transaction, _ = post_in_transaction(session, admin_id, kind, key, stock, as_of)
        setattr(item, models.cumulative, cumulative)
        values = {
            models.order_key: order.id,
            models.item_key: item.id,
            header_key: record.id,
            quantity_key: quantity,
            "product_id": item.product_id,
            "stock_transaction_id": transaction.id,
        }
        if models is PURCHASE:
            values.update(batch_id=stock.batch_id, storage_bin_id=stock.storage_bin_id)
        session.add(models.posting_item(**values))

    completed = all(
        getattr(item, models.cumulative) == item.ordered_quantity
        for item in items.values()
    )
    record_event(
        session,
        models,
        order,
        admin_id,
        models.completed if completed else models.partial,
        f"Posted {getattr(record, models.posting_prefix + '_number')}",
    )


def post_order(
    session: Session,
    models: OrderModels,
    order_id: UUID,
    admin_id: UUID,
    key: str,
    data,
    as_of: date,
):
    fingerprint = request_fingerprint(data)
    for attempt in range(3):
        try:
            with catalog_write(session):
                order = get_order(session, models, order_id, lock=True)
                posting_id = uuid4()
                number = (
                    "GR-" if models is PURCHASE else "SD-"
                ) + posting_id.hex.upper()
                values = {
                    "id": posting_id,
                    models.order_key: order_id,
                    models.actor: admin_id,
                    f"{models.posting_prefix}_number": number,
                    "idempotency_key": key,
                    "request_fingerprint": fingerprint,
                    "notes": data.notes,
                    "posted_on": as_of,
                }
                if models is PURCHASE:
                    values["supplier_delivery_reference"] = (
                        data.supplier_delivery_reference
                    )
                record, created = repository.claim_posting(session, models, values)
                if not created and (
                    getattr(record, models.order_key) != order_id
                    or record.request_fingerprint != fingerprint
                ):
                    raise CatalogConflict(
                        "Idempotency key already used with a different request"
                    )
                if created:
                    _apply(session, models, order, record, data, admin_id, as_of)
                return posting_response(models, record), created
        except DBAPIError as error:
            if attempt == 2 or getattr(error.orig, "sqlstate", None) not in {
                "40001",
                "40P01",
            }:
                raise
    raise AssertionError("Order posting retry loop exhausted")
