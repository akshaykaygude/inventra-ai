"""Draft order editing, confirmation snapshots and audited lifecycle."""

from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from inventra_ai.models import Product, SupplierProduct
from inventra_ai.repositories import orders as repository
from inventra_ai.repositories.orders import PURCHASE, OrderModels
from inventra_ai.repositories.procurement import update
from inventra_ai.schemas.purchase_order import (
    PurchaseOrderItemResponse,
    PurchaseOrderResponse,
)
from inventra_ai.schemas.sales_order import SalesOrderItemResponse, SalesOrderResponse
from inventra_ai.services.catalog import (
    CatalogConflict,
    CatalogNotFound,
    CatalogValidationError,
    catalog_write,
)
from inventra_ai.services.customer import get_customer
from inventra_ai.services.inventory_allocation import validate_unit
from inventra_ai.services.product import get_product
from inventra_ai.services.supplier import get_supplier
from inventra_ai.services.supplier_product import get_mapping
from inventra_ai.services.warehouse import get_warehouse


def get_order(session: Session, models: OrderModels, order_id: UUID, *, lock=False):
    order = repository.get_order(session, models, order_id, lock=lock)
    if order is None:
        raise CatalogNotFound("Order not found")
    return order


def get_item(session, models, order_id, item_id):
    item = repository.get_item(session, models, order_id, item_id)
    if item is None:
        raise CatalogNotFound("Order item not found")
    return item


def order_response(models: OrderModels, order):
    schema = PurchaseOrderResponse if models is PURCHASE else SalesOrderResponse
    return schema.model_validate(order)


def _item_response(models, item):
    schema = PurchaseOrderItemResponse if models is PURCHASE else SalesOrderItemResponse
    return schema.model_validate(item)


def _draft(order):
    if order.status != "DRAFT":
        raise CatalogConflict("Only draft orders can be edited")


def _validate_dates(order_date: date, expected: date | None):
    if expected is not None and expected < order_date:
        raise CatalogValidationError("Expected date must not precede the order date")


def lock_products(session, product_ids):
    ids = set(product_ids)
    products = session.scalars(
        select(Product)
        .where(Product.id.in_(ids))
        .order_by(Product.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if len(products) != len(ids):
        raise CatalogNotFound("Product not found")
    return {product.id: product for product in products}


def lock_party_and_warehouse(session, models, order):
    party_id = getattr(order, models.party_key)
    get_party = get_supplier if models is PURCHASE else get_customer
    party = get_party(session, party_id, lock=True)
    warehouse = get_warehouse(session, order.warehouse_id, lock=True)
    if not party.is_active or not warehouse.is_active:
        raise CatalogConflict("The order requires an active party and warehouse")


def record_event(session, models, order, admin_id, target, reason, *, creation=False):
    previous = None if creation else order.status
    order.status = target
    session.add(
        models.event(
            order_id=order.id,
            previous_status=previous,
            new_status=target,
            reason=reason,
            changed_by_admin_id=admin_id,
        )
    )
    session.flush()


def create_order(session, models, data, admin_id):
    with catalog_write(session):
        _validate_dates(data.order_date, getattr(data, models.expected))
        lock_party_and_warehouse(session, models, data)
        prefix = "PO" if models is PURCHASE else "SO"
        order = models.header(
            **data.model_dump(),
            order_number=f"{prefix}-{uuid4().hex.upper()}",
            created_by_admin_id=admin_id,
        )
        session.add(order)
        session.flush()
        record_event(
            session, models, order, admin_id, "DRAFT", "Order created", creation=True
        )
        return order_response(models, order)


def update_order(session, models, order_id, data):
    with catalog_write(session):
        order = get_order(session, models, order_id, lock=True)
        _draft(order)
        changes = data.model_dump(exclude_unset=True)
        _validate_dates(
            changes.get("order_date", order.order_date),
            changes.get(models.expected, getattr(order, models.expected)),
        )
        if "currency" in changes and changes["currency"] != order.currency:
            if repository.order_items(session, models, order.id):
                raise CatalogConflict(
                    "Remove draft items before changing order currency"
                )
        update(order, changes)
        session.flush()
        return order_response(models, order)


def validate_line(
    session,
    models,
    order,
    product,
    mapping_id,
    quantity,
    *,
    confirming=False,
    mapping=None,
):
    if not product.is_active:
        raise CatalogConflict("Order items require an active product")
    validate_unit(product, quantity)
    if models is PURCHASE:
        if mapping is None:
            mapping = get_mapping(session, mapping_id)
        if mapping.product_id != product.id or mapping.supplier_id != order.supplier_id:
            raise CatalogValidationError(
                "The supplier mapping does not match the order and product"
            )
        if not mapping.is_active:
            raise CatalogConflict("Purchase items require an active supplier mapping")
        if confirming and quantity < mapping.minimum_order_quantity:
            raise CatalogConflict("Ordered quantity is below the supplier minimum")
        currency, price = mapping.currency, mapping.purchase_price
    else:
        currency, price = product.currency, product.selling_price
    if currency != order.currency:
        raise CatalogValidationError("The price currency must match the order currency")
    return price


def add_item(session, models, order_id, data):
    with catalog_write(session):
        order = get_order(session, models, order_id, lock=True)
        _draft(order)
        product = get_product(session, data.product_id, lock=True)
        values = data.model_dump()
        default = validate_line(
            session,
            models,
            order,
            product,
            values.get("supplier_product_id"),
            data.ordered_quantity,
        )
        price = values[models.price]
        values[models.price] = default if price is None else price
        if models is PURCHASE:
            values["supplier_id"] = order.supplier_id
        item = models.item(
            **values,
            **{models.order_key: order.id},
            price_overridden=price is not None,
            unit_of_measure=product.unit_of_measure,
        )
        session.add(item)
        session.flush()
        return _item_response(models, item)


def update_item(session, models, order_id, item_id, data):
    with catalog_write(session):
        order = get_order(session, models, order_id, lock=True)
        _draft(order)
        item = get_item(session, models, order_id, item_id)
        product = get_product(session, item.product_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        default = validate_line(
            session,
            models,
            order,
            product,
            getattr(item, "supplier_product_id", None),
            changes.get("ordered_quantity", item.ordered_quantity),
        )
        if models.price in changes:
            override = changes[models.price]
            changes["price_overridden"] = override is not None
            changes[models.price] = default if override is None else override
        elif not item.price_overridden:
            changes[models.price] = default
        changes["unit_of_measure"] = product.unit_of_measure
        update(item, changes)
        session.flush()
        return _item_response(models, item)


def remove_item(session, models, order_id, item_id):
    with catalog_write(session):
        _draft(get_order(session, models, order_id, lock=True))
        session.delete(get_item(session, models, order_id, item_id))


def transition_order(session, models, order_id, admin_id, action, reason, as_of):
    with catalog_write(session):
        order = get_order(session, models, order_id, lock=True)
        if action == "confirm":
            _draft(order)
            items = repository.order_items(session, models, order_id, lock=True)
            if not items:
                raise CatalogConflict("At least one item is required before confirming")
            products = lock_products(session, (item.product_id for item in items))
            lock_party_and_warehouse(session, models, order)
            mappings = {}
            if models is PURCHASE:
                mappings = {
                    mapping.id: mapping
                    for mapping in session.scalars(
                        select(SupplierProduct).where(
                            SupplierProduct.id.in_(
                                [item.supplier_product_id for item in items]
                            )
                        )
                    )
                }
            for item in items:
                product = products[item.product_id]
                mapping_id = getattr(item, "supplier_product_id", None)
                price = validate_line(
                    session,
                    models,
                    order,
                    product,
                    mapping_id,
                    item.ordered_quantity,
                    confirming=True,
                    mapping=mappings.get(mapping_id),
                )
                if not item.price_overridden:
                    setattr(item, models.price, price)
                item.unit_of_measure = product.unit_of_measure
            order.confirmed_at = func.clock_timestamp()
            order.confirmed_on = as_of
            target = "CONFIRMED"
        elif action == "cancel" and order.status in {"DRAFT", "CONFIRMED"}:
            target = "CANCELLED"
        elif action == "close" and order.status == models.partial:
            target = "CLOSED"
        else:
            raise CatalogConflict(
                "This action is not allowed in the current order state"
            )
        record_event(session, models, order, admin_id, target, reason)
        return order_response(models, order)
