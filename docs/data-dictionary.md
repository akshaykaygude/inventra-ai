# Operational source data dictionary

Revision `20261210_0008` is the operational baseline. The table definitions below
describe the explicit analytical projections. Columns outside the projections
are excluded. All UUIDs are pseudonymous internal identifiers. Keys connect
business entities without exporting contact or authentication records.

Monetary source columns use the row currency or linked order currency. Physical
quantities use the product unit; order quantities and prices use the unit and
currency captured at confirmation. Calendar fields store dates without a timezone.

## `categories`

Target use is dim_category and current product enrichment.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `name` | VARCHAR(150) | No | - | Name |
| `is_active` | BOOLEAN | No | - | Is active |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `products`

Target use is dim_product, stock units and eligibility, demand identifiers.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `category_id` | UUID | No | `categories.id` | Category id |
| `sku` | VARCHAR(100) | No | - | Sku |
| `name` | VARCHAR(255) | No | - | Name |
| `unit_of_measure` | VARCHAR(30) | No | - | Unit of measure |
| `currency` | VARCHAR(3) | No | - | Currency |
| `requires_expiry_tracking` | BOOLEAN | No | - | Requires expiry tracking |
| `is_active` | BOOLEAN | No | - | Is active |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `suppliers`

Target use is dim_supplier and procurement joins.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `code` | VARCHAR(50) | No | - | Code |
| `country` | VARCHAR(2) | No | - | Country |
| `is_active` | BOOLEAN | No | - | Is active |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `supplier_products`

Target use is batch and purchase traceability, purchase mapping validation.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `supplier_id` | UUID | No | `suppliers.id` | Supplier id |
| `product_id` | UUID | No | `products.id` | Product id |
| `purchase_price` | NUMERIC(14, 2) | No | - | Purchase price per snapshotted or current unit, in source currency |
| `currency` | VARCHAR(3) | No | - | Currency |
| `lead_time_days` | INTEGER | No | - | Supplier mapping lead time in days |
| `is_active` | BOOLEAN | No | - | Is active |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `warehouses`

Target use is dim_warehouse and storage eligibility.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `code` | VARCHAR(50) | No | - | Code |
| `name` | VARCHAR(150) | No | - | Name |
| `country` | VARCHAR(2) | No | - | Country |
| `is_active` | BOOLEAN | No | - | Is active |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `storage_zones`

Target use is dim_storage_location and restricted-zone eligibility.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `warehouse_id` | UUID | No | `warehouses.id` | Warehouse id |
| `code` | VARCHAR(50) | No | - | Code |
| `storage_type` | VARCHAR(30) | No | - | Storage type |
| `is_active` | BOOLEAN | No | - | Is active |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `storage_bins`

Target use is dim_storage_location and movement warehouse joins.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `zone_id` | UUID | No | `storage_zones.id` | Zone id |
| `code` | VARCHAR(50) | No | - | Code |
| `is_active` | BOOLEAN | No | - | Is active |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `product_batches`

Target use is dim_batch and captured expiry attributes.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `product_id` | UUID | No | `products.id`, `supplier_products.product_id` | Product id |
| `supplier_product_id` | UUID | Yes | `supplier_products.id` | Supplier product id |
| `manufacturing_date` | DATE | Yes | - | Manufacturing date |
| `expiry_date` | DATE | Yes | - | Expiry date |
| `lifecycle_status` | VARCHAR(30) | No | - | Lifecycle status |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `batch_lifecycle_events`

Target use is batch lineage and source referential validation.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `batch_id` | UUID | No | `product_batches.id` | Batch id |
| `event_type` | VARCHAR(30) | No | - | Event type |
| `previous_status` | VARCHAR(30) | Yes | - | Previous status |
| `new_status` | VARCHAR(30) | No | - | New status |
| `previous_expiry_date` | DATE | Yes | - | Previous expiry date |
| `corrected_expiry_date` | DATE | Yes | - | Corrected expiry date |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `inventory_balances`

Target use is movement-ledger reconciliation and current physical stock.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `product_id` | UUID | No | `product_batches.product_id`, `products.id` | Product id |
| `batch_id` | UUID | Yes | `product_batches.id` | Batch id |
| `storage_bin_id` | UUID | No | `storage_bins.id` | Storage bin id |
| `quantity_on_hand` | NUMERIC(18, 3) | No | - | Current physical stock |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `stock_transactions`

Target use is fact_stock_movements transaction classification.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `transaction_type` | VARCHAR(30) | No | - | Transaction type |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `stock_movements`

Target use is fact_stock_movements and historical inventory reconstruction.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `transaction_id` | UUID | No | `stock_transactions.id` | Transaction id |
| `position` | INTEGER | No | - | Position |
| `inventory_balance_id` | UUID | No | `inventory_balances.id` | Inventory balance id |
| `product_id` | UUID | No | `inventory_balances.product_id`, `product_batches.product_id` | Product id |
| `batch_id` | UUID | Yes | `product_batches.id` | Batch id |
| `storage_bin_id` | UUID | No | `inventory_balances.storage_bin_id` | Storage bin id |
| `movement_direction` | VARCHAR(3) | No | - | Movement direction |
| `quantity` | NUMERIC(18, 3) | No | - | Quantity in the applicable product unit |
| `quantity_before` | NUMERIC(18, 3) | No | - | Physical stock before this movement |
| `quantity_after` | NUMERIC(18, 3) | No | - | Physical stock after this movement |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `purchase_orders`

Target use is purchase receipt dimensions, supplier predictions and expected delivery.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `supplier_id` | UUID | No | `suppliers.id` | Supplier id |
| `warehouse_id` | UUID | No | `warehouses.id` | Warehouse id |
| `currency` | VARCHAR(3) | No | - | Currency |
| `order_date` | DATE | No | - | Business date entered on the order |
| `confirmed_on` | DATE | Yes | - | Stored business day of confirmation |
| `confirmed_at` | TIMESTAMPTZ | Yes | - | Confirmation instant, converted to UTC |
| `expected_delivery_date` | DATE | Yes | - | Expected delivery date |
| `status` | VARCHAR(30) | No | - | Status |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `purchase_order_items`

Target use is confirmed purchase quantities, units, price snapshots and reconciliation.
Refresh reconciles the full table projection.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `purchase_order_id` | UUID | No | `purchase_orders.id` | Purchase order id |
| `product_id` | UUID | No | `products.id`, `supplier_products.product_id` | Product id |
| `supplier_product_id` | UUID | No | `supplier_products.id` | Supplier product id |
| `ordered_quantity` | NUMERIC(18, 3) | No | - | Ordered quantity in the applicable product unit |
| `received_quantity` | NUMERIC(18, 3) | No | - | Received quantity in the applicable product unit |
| `unit_purchase_price` | NUMERIC(14, 2) | No | - | Unit purchase price per snapshotted or current unit, in source currency |
| `unit_of_measure` | VARCHAR(30) | No | - | Unit of measure |

## `goods_receipts`

Target use is fact_purchase_receipts business date and order link.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `purchase_order_id` | UUID | No | `purchase_orders.id` | Purchase order id |
| `posted_on` | DATE | No | - | Stored posting business day |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `goods_receipt_items`

Target use is fact_purchase_receipts at immutable receipt-line grain.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `goods_receipt_id` | UUID | No | `goods_receipts.id` | Goods receipt id |
| `purchase_order_item_id` | UUID | No | `purchase_order_items.id` | Purchase order item id |
| `product_id` | UUID | No | `product_batches.product_id`, `purchase_order_items.product_id` | Product id |
| `batch_id` | UUID | Yes | `product_batches.id` | Batch id |
| `storage_bin_id` | UUID | No | `storage_bins.id` | Storage bin id |
| `received_quantity` | NUMERIC(18, 3) | No | - | Received quantity in the applicable product unit |
| `stock_transaction_id` | UUID | No | `stock_transactions.id` | Stock transaction id |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `sales_orders`

Target use is daily demand at confirmation and dispatch warehouse/currency.
Refresh uses `(updated_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `warehouse_id` | UUID | No | `warehouses.id` | Warehouse id |
| `currency` | VARCHAR(3) | No | - | Currency |
| `order_date` | DATE | No | - | Business date entered on the order |
| `confirmed_on` | DATE | Yes | - | Stored business day of confirmation |
| `confirmed_at` | TIMESTAMPTZ | Yes | - | Confirmation instant, converted to UTC |
| `status` | VARCHAR(30) | No | - | Status |
| `updated_at` | TIMESTAMPTZ | No | - | Last recorded change, converted to UTC |

## `sales_order_items`

Target use is confirmed demand, sales unit/price snapshots and reconciliation.
Refresh reconciles the full table projection.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `sales_order_id` | UUID | No | `sales_orders.id` | Sales order id |
| `product_id` | UUID | No | `products.id` | Product id |
| `ordered_quantity` | NUMERIC(18, 3) | No | - | Ordered quantity in the applicable product unit |
| `fulfilled_quantity` | NUMERIC(18, 3) | No | - | Fulfilled quantity in the applicable product unit |
| `unit_selling_price` | NUMERIC(14, 2) | No | - | Unit selling price per snapshotted or current unit, in source currency |
| `unit_of_measure` | VARCHAR(30) | No | - | Unit of measure |

## `sales_dispatches`

Target use is fact_sales_dispatches business date and order link.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `sales_order_id` | UUID | No | `sales_orders.id` | Sales order id |
| `posted_on` | DATE | No | - | Stored posting business day |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `sales_dispatch_items`

Target use is fact_sales_dispatches at immutable dispatch-line grain.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `sales_dispatch_id` | UUID | No | `sales_dispatches.id` | Sales dispatch id |
| `sales_order_item_id` | UUID | No | `sales_order_items.id` | Sales order item id |
| `product_id` | UUID | No | `sales_order_items.product_id` | Product id |
| `dispatched_quantity` | NUMERIC(18, 3) | No | - | Dispatched quantity in the applicable product unit |
| `stock_transaction_id` | UUID | No | `stock_transactions.id` | Stock transaction id |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `purchase_order_events`

Target use is purchase lifecycle and source referential validation.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `order_id` | UUID | No | `purchase_orders.id` | Order id |
| `previous_status` | VARCHAR(30) | Yes | - | Previous status |
| `new_status` | VARCHAR(30) | No | - | New status |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `sales_order_events`

Target use is sales lifecycle and source referential validation.
Refresh uses `(created_at, id)` with overlap.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `order_id` | UUID | No | `sales_orders.id` | Order id |
| `previous_status` | VARCHAR(30) | Yes | - | Previous status |
| `new_status` | VARCHAR(30) | No | - | New status |
| `created_at` | TIMESTAMPTZ | No | - | Recorded creation time, converted to UTC |

## `expiry_policies`

Target use is current captured expiry classification only.
Refresh reconciles the full table projection.
Privacy class is internal business data. The projection excludes contact, credential and free-text notes.

| Column | PostgreSQL type | Nullable | Key or reference | Meaning |
| --- | --- | --- | --- | --- |
| `id` | UUID | No | PK | Source UUID |
| `product_id` | UUID | Yes | `products.id` | Product id |
| `near_expiry_days` | INTEGER | No | - | Upper near-expiry threshold in days |
| `critical_expiry_days` | INTEGER | No | - | Upper critical-expiry threshold in days |
