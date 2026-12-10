"""Add customer, purchase, sales, fulfillment and lifecycle tables."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0008"
down_revision = "20261210_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_supplier_mapping_identity",
        "supplier_products",
        ["id", "product_id", "supplier_id"],
    )
    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("customer_type", sa.String(length=10), nullable=False),
        sa.Column("business_name", sa.String(length=255), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("gstin", sa.String(length=15), nullable=True),
        sa.Column("address_line_1", sa.String(length=255), nullable=True),
        sa.Column("address_line_2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=2), server_default="IN", nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "code ~ '^[A-Z0-9][A-Z0-9._-]*$'",
            name="ck_customer_code",
        ),
        sa.CheckConstraint(
            "country ~ '^[A-Z]{2}$'",
            name="ck_customer_country",
        ),
        sa.CheckConstraint(
            "customer_type IN ('INDIVIDUAL', 'BUSINESS')",
            name="ck_customer_type",
        ),
        sa.CheckConstraint(
            "gstin IS NULL OR (country = 'IN' AND gstin ~ "
            "'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')",
            name="ck_customer_gstin",
        ),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]'",
            name="ck_customer_name",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_customer_code"),
    )
    op.create_index(
        "ix_customer_active_country",
        "customers",
        ["is_active", "country"],
        unique=False,
    )
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_number", sa.String(length=100), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "CONFIRMED",
                "PARTIALLY_RECEIVED",
                "RECEIVED",
                "CANCELLED",
                "CLOSED",
                name="ck_purchase_order_status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')",
            name="ck_purchase_order_currency",
        ),
        sa.CheckConstraint(
            "expected_delivery_date >= order_date", name="ck_purchase_order_dates"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_admin_id"],
            ["admins.id"],
            name="fk_purchase_order_admin",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name="fk_purchase_order_supplier",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouses.id"],
            name="fk_purchase_order_warehouse",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "supplier_id", name="uq_purchase_order_supplier"),
        sa.UniqueConstraint("order_number", name="uq_purchase_order_number"),
    )
    op.create_index(
        "ix_purchase_order_date", "purchase_orders", ["order_date"], unique=False
    )
    op.create_index(
        "ix_purchase_order_party_status",
        "purchase_orders",
        ["supplier_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_order_warehouse_status",
        "purchase_orders",
        ["warehouse_id", "status"],
        unique=False,
    )
    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_product_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column(
            "ordered_quantity", sa.Numeric(precision=18, scale=3), nullable=False
        ),
        sa.Column(
            "received_quantity",
            sa.Numeric(precision=18, scale=3),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "unit_purchase_price", sa.Numeric(precision=14, scale=2), nullable=False
        ),
        sa.Column(
            "price_overridden",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "ordered_quantity > 0 AND ordered_quantity <> 'NaN' AND "
            "received_quantity >= 0 AND received_quantity <= "
            "ordered_quantity",
            name="ck_purchase_item_quantity",
        ),
        sa.CheckConstraint(
            "unit_purchase_price >= 0 AND unit_purchase_price <> 'NaN'",
            name="ck_purchase_item_price",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_purchase_item_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            name="fk_purchase_item_order_supplier",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_product_id", "product_id", "supplier_id"],
            [
                "supplier_products.id",
                "supplier_products.product_id",
                "supplier_products.supplier_id",
            ],
            name="fk_purchase_item_mapping",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "purchase_order_id", "product_id", name="uq_purchase_item_identity"
        ),
        sa.UniqueConstraint(
            "purchase_order_id", "product_id", name="uq_purchase_item_product"
        ),
    )
    op.create_index(
        "ix_purchase_item_mapping",
        "purchase_order_items",
        ["supplier_product_id"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_item_product", "purchase_order_items", ["product_id"], unique=False
    )
    op.create_table(
        "purchase_order_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("changed_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "previous_status",
            sa.Enum(
                "DRAFT",
                "CONFIRMED",
                "PARTIALLY_RECEIVED",
                "RECEIVED",
                "CANCELLED",
                "CLOSED",
                name="ck_purchase_event_previous",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.Enum(
                "DRAFT",
                "CONFIRMED",
                "PARTIALLY_RECEIVED",
                "RECEIVED",
                "CANCELLED",
                "CLOSED",
                name="ck_purchase_event_status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(previous_status IS NULL AND new_status = 'DRAFT') OR "
            "(previous_status IS NOT NULL AND ((previous_status = 'DRAFT' "
            "AND new_status IN ('CONFIRMED', 'CANCELLED')) OR "
            "(previous_status = 'CONFIRMED' AND new_status IN "
            "('PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')) OR "
            "(previous_status = 'PARTIALLY_RECEIVED' AND new_status IN "
            "('PARTIALLY_RECEIVED', 'RECEIVED', 'CLOSED'))))",
            name="ck_purchase_event_transition",
        ),
        sa.CheckConstraint(
            "reason ~ '[^[:space:]]'",
            name="ck_purchase_event_reason",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_admin_id"],
            ["admins.id"],
            name="fk_purchase_event_admin",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["purchase_orders.id"],
            name="fk_purchase_event_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_purchase_event_order",
        "purchase_order_events",
        ["order_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("received_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column("receipt_number", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("supplier_delivery_reference", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("posted_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_receipt_fingerprint",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id"],
            ["purchase_orders.id"],
            name="fk_receipt_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["received_by_admin_id"],
            ["admins.id"],
            name="fk_receipt_admin",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "purchase_order_id", name="uq_receipt_order_identity"
        ),
        sa.UniqueConstraint("receipt_number", name="uq_receipt_number"),
        sa.UniqueConstraint(
            "received_by_admin_id", "idempotency_key", name="uq_receipt_request"
        ),
    )
    op.create_index(
        "ix_receipt_order_date",
        "goods_receipts",
        ["purchase_order_id", "posted_on"],
        unique=False,
    )
    op.create_table(
        "goods_receipt_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("goods_receipt_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_item_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("storage_bin_id", sa.Uuid(), nullable=False),
        sa.Column("stock_transaction_id", sa.Uuid(), nullable=False),
        sa.Column(
            "received_quantity", sa.Numeric(precision=18, scale=3), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "received_quantity > 0 AND received_quantity <> 'NaN'",
            name="ck_receipt_line_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id", "product_id"],
            ["product_batches.id", "product_batches.product_id"],
            name="fk_receipt_line_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["goods_receipt_id", "purchase_order_id"],
            ["goods_receipts.id", "goods_receipts.purchase_order_id"],
            name="fk_receipt_line_header",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_item_id", "purchase_order_id", "product_id"],
            [
                "purchase_order_items.id",
                "purchase_order_items.purchase_order_id",
                "purchase_order_items.product_id",
            ],
            name="fk_receipt_line_order_item",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stock_transaction_id"],
            ["stock_transactions.id"],
            name="fk_receipt_line_stock_transaction",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["storage_bin_id"],
            ["storage_bins.id"],
            name="fk_receipt_line_bin",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stock_transaction_id", name="uq_receipt_stock_link"),
    )
    op.create_index(
        "ix_receipt_items_header",
        "goods_receipt_items",
        ["goods_receipt_id"],
        unique=False,
    )
    op.create_index(
        "ix_receipt_items_order_item",
        "goods_receipt_items",
        ["purchase_order_item_id"],
        unique=False,
    )
    op.create_table(
        "sales_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_number", sa.String(length=100), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("expected_dispatch_date", sa.Date(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "CONFIRMED",
                "PARTIALLY_FULFILLED",
                "FULFILLED",
                "CANCELLED",
                "CLOSED",
                name="ck_sales_order_status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')",
            name="ck_sales_order_currency",
        ),
        sa.CheckConstraint(
            "expected_dispatch_date >= order_date", name="ck_sales_order_dates"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_admin_id"],
            ["admins.id"],
            name="fk_sales_order_admin",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name="fk_sales_order_customer",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouses.id"],
            name="fk_sales_order_warehouse",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_number", name="uq_sales_order_number"),
    )
    op.create_index("ix_sales_order_date", "sales_orders", ["order_date"], unique=False)
    op.create_index(
        "ix_sales_order_party_status",
        "sales_orders",
        ["customer_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_sales_order_warehouse_status",
        "sales_orders",
        ["warehouse_id", "status"],
        unique=False,
    )
    op.create_table(
        "sales_order_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sales_order_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column(
            "ordered_quantity", sa.Numeric(precision=18, scale=3), nullable=False
        ),
        sa.Column(
            "fulfilled_quantity",
            sa.Numeric(precision=18, scale=3),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "unit_selling_price", sa.Numeric(precision=14, scale=2), nullable=False
        ),
        sa.Column(
            "price_overridden",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "ordered_quantity > 0 AND ordered_quantity <> 'NaN' AND "
            "fulfilled_quantity >= 0 AND fulfilled_quantity <= "
            "ordered_quantity",
            name="ck_sales_item_quantity",
        ),
        sa.CheckConstraint(
            "unit_selling_price >= 0 AND unit_selling_price <> 'NaN'",
            name="ck_sales_item_price",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_sales_item_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["sales_order_id"],
            ["sales_orders.id"],
            name="fk_sales_item_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "sales_order_id", "product_id", name="uq_sales_item_identity"
        ),
        sa.UniqueConstraint(
            "sales_order_id", "product_id", name="uq_sales_item_product"
        ),
    )
    op.create_index(
        "ix_sales_item_product", "sales_order_items", ["product_id"], unique=False
    )
    op.create_table(
        "sales_order_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("changed_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "previous_status",
            sa.Enum(
                "DRAFT",
                "CONFIRMED",
                "PARTIALLY_FULFILLED",
                "FULFILLED",
                "CANCELLED",
                "CLOSED",
                name="ck_sales_event_previous",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.Enum(
                "DRAFT",
                "CONFIRMED",
                "PARTIALLY_FULFILLED",
                "FULFILLED",
                "CANCELLED",
                "CLOSED",
                name="ck_sales_event_status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(previous_status IS NULL AND new_status = 'DRAFT') OR "
            "(previous_status IS NOT NULL AND ((previous_status = 'DRAFT' "
            "AND new_status IN ('CONFIRMED', 'CANCELLED')) OR "
            "(previous_status = 'CONFIRMED' AND new_status IN "
            "('PARTIALLY_FULFILLED', 'FULFILLED', 'CANCELLED')) OR "
            "(previous_status = 'PARTIALLY_FULFILLED' AND new_status IN "
            "('PARTIALLY_FULFILLED', 'FULFILLED', 'CLOSED'))))",
            name="ck_sales_event_transition",
        ),
        sa.CheckConstraint(
            "reason ~ '[^[:space:]]'",
            name="ck_sales_event_reason",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_admin_id"],
            ["admins.id"],
            name="fk_sales_event_admin",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["sales_orders.id"],
            name="fk_sales_event_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_sales_event_order",
        "sales_order_events",
        ["order_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "sales_dispatches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sales_order_id", sa.Uuid(), nullable=False),
        sa.Column("dispatched_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column("dispatch_number", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("posted_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_dispatch_fingerprint",
        ),
        sa.ForeignKeyConstraint(
            ["dispatched_by_admin_id"],
            ["admins.id"],
            name="fk_dispatch_admin",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["sales_order_id"],
            ["sales_orders.id"],
            name="fk_dispatch_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dispatch_number", name="uq_dispatch_number"),
        sa.UniqueConstraint(
            "dispatched_by_admin_id", "idempotency_key", name="uq_dispatch_request"
        ),
        sa.UniqueConstraint("id", "sales_order_id", name="uq_dispatch_order_identity"),
    )
    op.create_index(
        "ix_dispatch_order_date",
        "sales_dispatches",
        ["sales_order_id", "posted_on"],
        unique=False,
    )
    op.create_table(
        "sales_dispatch_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sales_dispatch_id", sa.Uuid(), nullable=False),
        sa.Column("sales_order_id", sa.Uuid(), nullable=False),
        sa.Column("sales_order_item_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("stock_transaction_id", sa.Uuid(), nullable=False),
        sa.Column(
            "dispatched_quantity", sa.Numeric(precision=18, scale=3), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "dispatched_quantity > 0 AND dispatched_quantity <> 'NaN'",
            name="ck_dispatch_line_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["sales_dispatch_id", "sales_order_id"],
            ["sales_dispatches.id", "sales_dispatches.sales_order_id"],
            name="fk_dispatch_line_header",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["sales_order_item_id", "sales_order_id", "product_id"],
            [
                "sales_order_items.id",
                "sales_order_items.sales_order_id",
                "sales_order_items.product_id",
            ],
            name="fk_dispatch_line_order_item",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stock_transaction_id"],
            ["stock_transactions.id"],
            name="fk_dispatch_line_stock_transaction",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stock_transaction_id", name="uq_dispatch_stock_link"),
    )
    op.create_index(
        "ix_dispatch_items_header",
        "sales_dispatch_items",
        ["sales_dispatch_id"],
        unique=False,
    )
    op.create_index(
        "ix_dispatch_items_order_item",
        "sales_dispatch_items",
        ["sales_order_item_id"],
        unique=False,
    )
    op.execute("""
        CREATE FUNCTION reject_order_history_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Order identity and posted history are immutable'
                USING ERRCODE = '23514', CONSTRAINT = TG_NAME;
        END;
        $$
    """)
    for table in (
        "goods_receipts",
        "goods_receipt_items",
        "sales_dispatches",
        "sales_dispatch_items",
        "purchase_order_events",
        "sales_order_events",
    ):
        op.execute(
            f"CREATE TRIGGER ck_{table}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_order_history_change()"
        )
    op.execute(
        "CREATE TRIGGER ck_customer_immutable BEFORE UPDATE ON customers FOR EACH ROW "
        "WHEN (OLD.id IS DISTINCT FROM NEW.id OR OLD.code IS DISTINCT FROM NEW.code "
        "OR OLD.created_at IS DISTINCT FROM NEW.created_at) "
        "EXECUTE FUNCTION reject_order_history_change()"
    )


def downgrade() -> None:
    op.drop_table("sales_dispatch_items")
    op.drop_table("sales_dispatches")
    op.drop_table("sales_order_events")
    op.drop_table("sales_order_items")
    op.drop_table("sales_orders")
    op.drop_table("goods_receipt_items")
    op.drop_table("goods_receipts")
    op.drop_table("purchase_order_events")
    op.drop_table("purchase_order_items")
    op.drop_table("purchase_orders")
    op.drop_table("customers")
    op.execute("DROP FUNCTION reject_order_history_change()")
    op.drop_constraint(
        "uq_supplier_mapping_identity", "supplier_products", type_="unique"
    )
