"""Create the analytical star schema and pipeline metadata."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261210_0009"
down_revision = "20261210_0008"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA analytics")
    op.create_table(
        "dim_date",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("is_weekend", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("date"),
        schema="analytics",
    )
    op.create_table(
        "dim_category",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_table(
        "dim_product",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("requires_expiry_tracking", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_type", "category_id"],
            ["analytics.dim_category.source_type", "analytics.dim_category.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_table(
        "dim_supplier",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_table(
        "dim_warehouse",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_table(
        "dim_storage_location",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("zone_id", sa.Uuid(), nullable=False),
        sa.Column("bin_code", sa.String(length=50), nullable=False),
        sa.Column("storage_type", sa.String(length=30), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_type", "warehouse_id"],
            ["analytics.dim_warehouse.source_type", "analytics.dim_warehouse.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_table(
        "dim_batch",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_product_id", sa.Uuid(), nullable=True),
        sa.Column("manufacturing_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("lifecycle_status", sa.String(length=30), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_type", "product_id"],
            ["analytics.dim_product.source_type", "analytics.dim_product.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_table(
        "fact_stock_movements",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("balance_id", sa.Uuid(), nullable=False),
        sa.Column("storage_bin_id", sa.Uuid(), nullable=False),
        sa.Column("movement_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("transaction_type", sa.String(length=30), nullable=False),
        sa.Column("direction", sa.String(length=3), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=3), nullable=False),
        sa.Column("quantity_before", sa.Numeric(precision=28, scale=3), nullable=False),
        sa.Column("quantity_after", sa.Numeric(precision=28, scale=3), nullable=False),
        sa.Column("anomaly_label", sa.Boolean(), nullable=True),
        sa.CheckConstraint(
            "(direction = 'IN' AND quantity_after = quantity_before + "
            "quantity) OR (direction = 'OUT' AND quantity_after = "
            "quantity_before - quantity)",
            name="ck_analytics_movement_arithmetic",
        ),
        sa.CheckConstraint(
            "quantity > 0 AND quantity_before >= 0 AND quantity_after >= 0",
            name="ck_analytics_movement_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["date"],
            ["analytics.dim_date.date"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "batch_id"],
            ["analytics.dim_batch.source_type", "analytics.dim_batch.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "product_id"],
            ["analytics.dim_product.source_type", "analytics.dim_product.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "storage_bin_id"],
            [
                "analytics.dim_storage_location.source_type",
                "analytics.dim_storage_location.id",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "warehouse_id"],
            ["analytics.dim_warehouse.source_type", "analytics.dim_warehouse.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_index(
        "ix_fact_stock_movements_batch",
        "fact_stock_movements",
        ["batch_id"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_stock_movements_product_date",
        "fact_stock_movements",
        ["product_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_stock_movements_warehouse_date",
        "fact_stock_movements",
        ["warehouse_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "fact_purchase_receipts",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_item_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=3), nullable=False),
        sa.Column(
            "unit_purchase_price", sa.Numeric(precision=28, scale=2), nullable=False
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column("delivery_delay_days", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "quantity > 0 AND unit_purchase_price >= 0", name="ck_analytics_receipt"
        ),
        sa.ForeignKeyConstraint(
            ["date"],
            ["analytics.dim_date.date"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "batch_id"],
            ["analytics.dim_batch.source_type", "analytics.dim_batch.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "product_id"],
            ["analytics.dim_product.source_type", "analytics.dim_product.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "supplier_id"],
            ["analytics.dim_supplier.source_type", "analytics.dim_supplier.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "warehouse_id"],
            ["analytics.dim_warehouse.source_type", "analytics.dim_warehouse.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_index(
        "ix_fact_purchase_receipts_batch",
        "fact_purchase_receipts",
        ["batch_id"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_purchase_receipts_product_date",
        "fact_purchase_receipts",
        ["product_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_purchase_receipts_warehouse_date",
        "fact_purchase_receipts",
        ["warehouse_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "fact_sales_dispatches",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column("sales_order_id", sa.Uuid(), nullable=False),
        sa.Column("sales_order_item_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=3), nullable=False),
        sa.Column(
            "unit_selling_price", sa.Numeric(precision=28, scale=2), nullable=False
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.CheckConstraint(
            "quantity > 0 AND unit_selling_price >= 0", name="ck_analytics_dispatch"
        ),
        sa.ForeignKeyConstraint(
            ["date"],
            ["analytics.dim_date.date"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "product_id"],
            ["analytics.dim_product.source_type", "analytics.dim_product.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "warehouse_id"],
            ["analytics.dim_warehouse.source_type", "analytics.dim_warehouse.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "id"),
        schema="analytics",
    )
    op.create_index(
        "ix_fact_sales_dispatches_product_date",
        "fact_sales_dispatches",
        ["product_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_sales_dispatches_warehouse_date",
        "fact_sales_dispatches",
        ["warehouse_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "fact_daily_demand",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column(
            "confirmed_demand_quantity",
            sa.Numeric(precision=28, scale=3),
            nullable=True,
        ),
        sa.Column(
            "fulfilled_quantity", sa.Numeric(precision=28, scale=3), nullable=False
        ),
        sa.Column("demand_observed", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "confirmed_demand_quantity >= 0 AND fulfilled_quantity >= 0",
            name="ck_analytics_demand",
        ),
        sa.ForeignKeyConstraint(
            ["date"],
            ["analytics.dim_date.date"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "product_id"],
            ["analytics.dim_product.source_type", "analytics.dim_product.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "warehouse_id"],
            ["analytics.dim_warehouse.source_type", "analytics.dim_warehouse.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "date", "product_id", "warehouse_id"),
        schema="analytics",
    )
    op.create_index(
        "ix_fact_daily_demand_product_date",
        "fact_daily_demand",
        ["product_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_daily_demand_warehouse_date",
        "fact_daily_demand",
        ["warehouse_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "fact_inventory_daily_snapshot",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column(
            "quantity_on_hand", sa.Numeric(precision=28, scale=3), nullable=False
        ),
        sa.Column(
            "eligible_quantity", sa.Numeric(precision=28, scale=3), nullable=True
        ),
        sa.Column("history_kind", sa.String(length=24), nullable=False),
        sa.CheckConstraint(
            "quantity_on_hand >= 0 AND eligible_quantity BETWEEN 0 AND "
            "quantity_on_hand",
            name="ck_analytics_inventory",
        ),
        sa.ForeignKeyConstraint(
            ["date"],
            ["analytics.dim_date.date"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "product_id"],
            ["analytics.dim_product.source_type", "analytics.dim_product.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "warehouse_id"],
            ["analytics.dim_warehouse.source_type", "analytics.dim_warehouse.id"],
        ),
        sa.PrimaryKeyConstraint("source_type", "date", "product_id", "warehouse_id"),
        schema="analytics",
    )
    op.create_index(
        "ix_fact_inventory_daily_snapshot_product_date",
        "fact_inventory_daily_snapshot",
        ["product_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_inventory_daily_snapshot_warehouse_date",
        "fact_inventory_daily_snapshot",
        ["warehouse_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "fact_batch_expiry_snapshot",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=30), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column(
            "quantity_on_hand", sa.Numeric(precision=28, scale=3), nullable=False
        ),
        sa.Column(
            "eligible_quantity", sa.Numeric(precision=28, scale=3), nullable=True
        ),
        sa.Column("manufacturing_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("lifecycle_status", sa.String(length=30), nullable=True),
        sa.Column("expiry_classification", sa.String(length=20), nullable=True),
        sa.Column("history_kind", sa.String(length=24), nullable=False),
        sa.CheckConstraint(
            "quantity_on_hand >= 0 AND eligible_quantity BETWEEN 0 AND "
            "quantity_on_hand",
            name="ck_analytics_expiry",
        ),
        sa.ForeignKeyConstraint(
            ["date"],
            ["analytics.dim_date.date"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "batch_id"],
            ["analytics.dim_batch.source_type", "analytics.dim_batch.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "product_id"],
            ["analytics.dim_product.source_type", "analytics.dim_product.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_type", "warehouse_id"],
            ["analytics.dim_warehouse.source_type", "analytics.dim_warehouse.id"],
        ),
        sa.PrimaryKeyConstraint(
            "source_type", "date", "product_id", "warehouse_id", "batch_id"
        ),
        schema="analytics",
    )
    op.create_index(
        "ix_fact_batch_expiry_snapshot_batch",
        "fact_batch_expiry_snapshot",
        ["batch_id"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_batch_expiry_snapshot_product_date",
        "fact_batch_expiry_snapshot",
        ["product_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_index(
        "ix_fact_batch_expiry_snapshot_warehouse_date",
        "fact_batch_expiry_snapshot",
        ["warehouse_id", "date"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "pipeline_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("pipeline_name", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("extracted_rows", sa.Integer(), nullable=False),
        sa.Column("transformed_rows", sa.Integer(), nullable=False),
        sa.Column("loaded_rows", sa.Integer(), nullable=False),
        sa.Column("rejected_rows", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.String(length=12), nullable=False),
        sa.Column("watermark", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("failure_reason", sa.String(length=80), nullable=True),
        sa.Column(
            "provenance", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('RUNNING','SUCCESS','FAILED','ABANDONED')",
            name="ck_pipeline_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="analytics",
    )
    op.create_index(
        "ix_pipeline_runs_started",
        "pipeline_runs",
        ["started_at"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "pipeline_watermarks",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("source_table", sa.String(length=60), nullable=False),
        sa.Column("cursor_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cursor_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("source_type", "source_table"),
        schema="analytics",
    )
    op.create_table(
        "data_quality_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("check_name", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=10), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("affected_rows", sa.Integer(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("affected_rows >= 0", name="ck_quality_affected"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analytics.pipeline_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="analytics",
    )
    op.create_index(
        "ix_quality_run",
        "data_quality_results",
        ["run_id"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_name", sa.String(length=60), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("schema_version", sa.String(length=12), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.Numeric(precision=20, scale=0), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analytics.pipeline_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_type", "dataset_name", "version", name="uq_dataset_version"
        ),
        schema="analytics",
    )
    op.create_index(
        "ix_dataset_created",
        "dataset_versions",
        ["created_at"],
        unique=False,
        schema="analytics",
    )
    op.create_table(
        "source_records",
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("source_table", sa.String(length=60), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("source_type", "source_table", "id"),
        schema="analytics",
    )


def downgrade():
    op.drop_table("source_records", schema="analytics")
    op.drop_table("dataset_versions", schema="analytics")
    op.drop_table("data_quality_results", schema="analytics")
    op.drop_table("pipeline_watermarks", schema="analytics")
    op.drop_table("pipeline_runs", schema="analytics")
    op.drop_table("fact_batch_expiry_snapshot", schema="analytics")
    op.drop_table("fact_inventory_daily_snapshot", schema="analytics")
    op.drop_table("fact_daily_demand", schema="analytics")
    op.drop_table("fact_sales_dispatches", schema="analytics")
    op.drop_table("fact_purchase_receipts", schema="analytics")
    op.drop_table("fact_stock_movements", schema="analytics")
    op.drop_table("dim_batch", schema="analytics")
    op.drop_table("dim_storage_location", schema="analytics")
    op.drop_table("dim_warehouse", schema="analytics")
    op.drop_table("dim_supplier", schema="analytics")
    op.drop_table("dim_product", schema="analytics")
    op.drop_table("dim_category", schema="analytics")
    op.drop_table("dim_date", schema="analytics")
    op.execute("DROP SCHEMA analytics")
