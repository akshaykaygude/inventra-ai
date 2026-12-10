"""Explicit privacy-reviewed projections of operational tables."""

from dataclasses import dataclass

from inventra_ai import models
from inventra_ai.db.base import Base


@dataclass(frozen=True)
class Source:
    columns: tuple[str, ...]
    cursor: str | None


def source(columns: str, cursor: str | None = "updated_at") -> Source:
    return Source(
        tuple(("id " + columns).split()) + ((cursor,) if cursor else ()), cursor
    )


SOURCES = {
    "categories": source("name is_active created_at"),
    "products": source(
        "category_id sku name unit_of_measure currency "
        "requires_expiry_tracking is_active created_at"
    ),
    "suppliers": source("code country is_active created_at"),
    "supplier_products": source(
        "supplier_id product_id purchase_price currency lead_time_days is_active"
    ),
    "warehouses": source("code name country is_active created_at"),
    "storage_zones": source("warehouse_id code storage_type is_active"),
    "storage_bins": source("zone_id code is_active"),
    "product_batches": source(
        "product_id supplier_product_id manufacturing_date expiry_date "
        "lifecycle_status created_at"
    ),
    "batch_lifecycle_events": source(
        "batch_id event_type previous_status new_status "
        "previous_expiry_date corrected_expiry_date",
        "created_at",
    ),
    "inventory_balances": source("product_id batch_id storage_bin_id quantity_on_hand"),
    "stock_transactions": source("transaction_type", "created_at"),
    "stock_movements": source(
        "transaction_id position inventory_balance_id product_id batch_id "
        "storage_bin_id movement_direction quantity quantity_before "
        "quantity_after",
        "created_at",
    ),
    "purchase_orders": source(
        "supplier_id warehouse_id currency order_date confirmed_on "
        "confirmed_at expected_delivery_date status"
    ),
    "purchase_order_items": source(
        "purchase_order_id product_id supplier_product_id "
        "ordered_quantity received_quantity unit_purchase_price "
        "unit_of_measure",
        None,
    ),
    "goods_receipts": source("purchase_order_id posted_on", "created_at"),
    "goods_receipt_items": source(
        "goods_receipt_id purchase_order_item_id product_id batch_id "
        "storage_bin_id received_quantity stock_transaction_id",
        "created_at",
    ),
    "sales_orders": source(
        "warehouse_id currency order_date confirmed_on confirmed_at status"
    ),
    "sales_order_items": source(
        "sales_order_id product_id ordered_quantity fulfilled_quantity "
        "unit_selling_price unit_of_measure",
        None,
    ),
    "sales_dispatches": source("sales_order_id posted_on", "created_at"),
    "sales_dispatch_items": source(
        "sales_dispatch_id sales_order_item_id product_id "
        "dispatched_quantity stock_transaction_id",
        "created_at",
    ),
    "purchase_order_events": source(
        "order_id previous_status new_status", "created_at"
    ),
    "sales_order_events": source("order_id previous_status new_status", "created_at"),
    "expiry_policies": source("product_id near_expiry_days critical_expiry_days", None),
}


def source_table(name: str):
    # Importing models registers operational metadata without database reflection.
    assert models.Admin.__table__.metadata is Base.metadata
    return Base.metadata.tables[name]
