"""Analytics schema. All analytical keys include independent source provenance."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from inventra_ai.db.base import Base

SCHEMA = "analytics"


def table(name, *fields):
    return Table(name, Base.metadata, *fields, schema=SCHEMA)


def provenance():
    return Column("source_type", String(15), primary_key=True)


def identifier(name="id", *, key=False, nullable=False):
    return Column(name, Uuid(), primary_key=key, nullable=nullable)


def metric(name, *, nullable=False, money=False):
    return Column(name, Numeric(28, 2 if money else 3), nullable=nullable)


def value(name, kind, *, nullable=False, key=False):
    return Column(name, kind, nullable=nullable, primary_key=key)


def joins(field, dimension):
    return ForeignKeyConstraint(
        ["source_type", field],
        [f"analytics.{dimension}.source_type", f"analytics.{dimension}.id"],
    )


def dimension(name, *fields):
    return table(name, provenance(), identifier(key=True), *fields)


dim_date = table(
    "dim_date",
    value("date", Date(), key=True),
    value("year", Integer()),
    value("month", Integer()),
    value("day_of_week", Integer()),
    value("is_weekend", Boolean()),
)
dim_category = dimension(
    "dim_category", value("name", String(150)), value("is_active", Boolean())
)
dim_product = dimension(
    "dim_product",
    identifier("category_id"),
    value("sku", String(100)),
    value("name", String(255)),
    value("unit_of_measure", String(30)),
    value("currency", String(3)),
    value("requires_expiry_tracking", Boolean()),
    value("is_active", Boolean()),
    value("created_at", DateTime(timezone=True)),
    value("updated_at", DateTime(timezone=True)),
    joins("category_id", "dim_category"),
)
dim_supplier = dimension(
    "dim_supplier",
    value("code", String(50)),
    value("country", String(2)),
    value("is_active", Boolean()),
)
dim_warehouse = dimension(
    "dim_warehouse",
    value("code", String(50)),
    value("name", String(150)),
    value("country", String(2)),
    value("is_active", Boolean()),
)
dim_storage_location = dimension(
    "dim_storage_location",
    identifier("warehouse_id"),
    identifier("zone_id"),
    value("bin_code", String(50)),
    value("storage_type", String(30)),
    value("is_active", Boolean()),
    joins("warehouse_id", "dim_warehouse"),
)
dim_batch = dimension(
    "dim_batch",
    identifier("product_id"),
    identifier("supplier_product_id", nullable=True),
    value("manufacturing_date", Date(), nullable=True),
    value("expiry_date", Date(), nullable=True),
    value("lifecycle_status", String(30)),
    value("updated_at", DateTime(timezone=True)),
    joins("product_id", "dim_product"),
)


def fact(
    name, *fields, batch=False, composite=False, supplier=False, warehouse_key=False
):
    keys = () if composite else (identifier(key=True),)
    common = (
        provenance(),
        *keys,
        Column(
            "date",
            Date(),
            ForeignKey("analytics.dim_date.date"),
            nullable=False,
            primary_key=composite,
        ),
        identifier("product_id", key=composite),
        identifier("warehouse_id", key=composite or warehouse_key),
        value("unit_of_measure", String(30)),
        joins("product_id", "dim_product"),
        joins("warehouse_id", "dim_warehouse"),
        Index(f"ix_{name}_product_date", "product_id", "date"),
        Index(f"ix_{name}_warehouse_date", "warehouse_id", "date"),
    )
    batch_fields = (
        (
            identifier("batch_id", key=composite, nullable=not composite),
            joins("batch_id", "dim_batch"),
            Index(f"ix_{name}_batch", "batch_id"),
        )
        if batch
        else ()
    )
    supplier_fields = (
        (identifier("supplier_id"), joins("supplier_id", "dim_supplier"))
        if supplier
        else ()
    )
    return table(name, *common, *batch_fields, *supplier_fields, *fields)


fact_stock_movements = fact(
    "fact_stock_movements",
    identifier("transaction_id"),
    identifier("balance_id"),
    identifier("storage_bin_id"),
    joins("storage_bin_id", "dim_storage_location"),
    value("movement_timestamp", DateTime(timezone=True)),
    value("transaction_type", String(30)),
    value("direction", String(3)),
    metric("quantity"),
    metric("quantity_before"),
    metric("quantity_after"),
    value("anomaly_label", Boolean(), nullable=True),
    CheckConstraint(
        "quantity > 0 AND quantity_before >= 0 AND quantity_after >= 0",
        name="ck_analytics_movement_quantity",
    ),
    CheckConstraint(
        "(direction = 'IN' AND quantity_after = quantity_before + quantity) OR "
        "(direction = 'OUT' AND quantity_after = quantity_before - quantity)",
        name="ck_analytics_movement_arithmetic",
    ),
    batch=True,
)
fact_purchase_receipts = fact(
    "fact_purchase_receipts",
    identifier("purchase_order_id"),
    identifier("purchase_order_item_id"),
    identifier("transaction_id"),
    metric("quantity"),
    metric("unit_purchase_price", money=True),
    value("currency", String(3)),
    value("lead_time_days", Integer(), nullable=True),
    value("delivery_delay_days", Integer(), nullable=True),
    CheckConstraint(
        "quantity > 0 AND unit_purchase_price >= 0", name="ck_analytics_receipt"
    ),
    batch=True,
    supplier=True,
)
fact_sales_dispatches = fact(
    "fact_sales_dispatches",
    identifier("sales_order_id"),
    identifier("sales_order_item_id"),
    identifier("transaction_id"),
    metric("quantity"),
    metric("unit_selling_price", money=True),
    value("currency", String(3)),
    CheckConstraint(
        "quantity > 0 AND unit_selling_price >= 0", name="ck_analytics_dispatch"
    ),
)
fact_daily_demand = fact(
    "fact_daily_demand",
    metric("confirmed_demand_quantity", nullable=True),
    metric("fulfilled_quantity"),
    value("demand_observed", Boolean()),
    CheckConstraint(
        "confirmed_demand_quantity >= 0 AND fulfilled_quantity >= 0",
        name="ck_analytics_demand",
    ),
    composite=True,
)
fact_inventory_daily_snapshot = fact(
    "fact_inventory_daily_snapshot",
    metric("quantity_on_hand"),
    metric("eligible_quantity", nullable=True),
    value("history_kind", String(24)),
    CheckConstraint(
        "quantity_on_hand >= 0 AND eligible_quantity BETWEEN 0 AND quantity_on_hand",
        name="ck_analytics_inventory",
    ),
    composite=True,
)
fact_batch_expiry_snapshot = fact(
    "fact_batch_expiry_snapshot",
    metric("quantity_on_hand"),
    metric("eligible_quantity", nullable=True),
    value("manufacturing_date", Date(), nullable=True),
    value("expiry_date", Date(), nullable=True),
    value("lifecycle_status", String(30), nullable=True),
    value("expiry_classification", String(20), nullable=True),
    value("history_kind", String(24)),
    CheckConstraint(
        "quantity_on_hand >= 0 AND eligible_quantity BETWEEN 0 AND quantity_on_hand",
        name="ck_analytics_expiry",
    ),
    batch=True,
    composite=True,
)

pipeline_runs = table(
    "pipeline_runs",
    identifier(key=True),
    value("source_type", String(15)),
    value("pipeline_name", String(40)),
    value("status", String(12)),
    value("started_at", DateTime(timezone=True)),
    value("completed_at", DateTime(timezone=True), nullable=True),
    *(
        value(f"{name}_rows", Integer())
        for name in ("extracted", "transformed", "loaded", "rejected")
    ),
    value("schema_version", String(12)),
    value("watermark", JSONB(), nullable=True),
    value("failure_reason", String(80), nullable=True),
    value("provenance", JSONB()),
    CheckConstraint(
        "status IN ('RUNNING','SUCCESS','FAILED','ABANDONED')",
        name="ck_pipeline_status",
    ),
    Index("ix_pipeline_runs_started", "started_at"),
)
pipeline_watermarks = table(
    "pipeline_watermarks",
    provenance(),
    value("source_table", String(60), key=True),
    value("cursor_at", DateTime(timezone=True)),
    identifier("cursor_id"),
)
data_quality_results = table(
    "data_quality_results",
    identifier(key=True),
    Column("run_id", Uuid(), ForeignKey("analytics.pipeline_runs.id"), nullable=False),
    value("check_name", String(100)),
    value("severity", String(10)),
    value("passed", Boolean()),
    value("affected_rows", Integer()),
    value("details", JSONB()),
    Index("ix_quality_run", "run_id"),
    CheckConstraint("affected_rows >= 0", name="ck_quality_affected"),
)
dataset_versions = table(
    "dataset_versions",
    identifier(key=True),
    Column("run_id", Uuid(), ForeignKey("analytics.pipeline_runs.id"), nullable=False),
    value("dataset_name", String(60)),
    value("version", String(64)),
    value("source_type", String(15)),
    value("schema_version", String(12)),
    value("checksum", String(64)),
    value("row_count", Integer()),
    value("size_bytes", Numeric(20, 0)),
    value("created_at", DateTime(timezone=True)),
    value("manifest", JSONB()),
    UniqueConstraint(
        "source_type", "dataset_name", "version", name="uq_dataset_version"
    ),
    Index("ix_dataset_created", "created_at"),
)
source_records = table(
    "source_records",
    provenance(),
    value("source_table", String(60), key=True),
    identifier("id", key=True),
    value("payload", JSONB()),
)

DIMENSIONS = (
    dim_date,
    dim_category,
    dim_product,
    dim_supplier,
    dim_warehouse,
    dim_storage_location,
    dim_batch,
)
FACTS = (
    fact_stock_movements,
    fact_purchase_receipts,
    fact_sales_dispatches,
    fact_daily_demand,
    fact_inventory_daily_snapshot,
    fact_batch_expiry_snapshot,
)
TABLES = (
    *DIMENSIONS,
    *FACTS,
    pipeline_runs,
    pipeline_watermarks,
    data_quality_results,
    dataset_versions,
    source_records,
)
