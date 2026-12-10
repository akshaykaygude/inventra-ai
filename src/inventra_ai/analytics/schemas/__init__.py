"""API query contracts and JSON response envelope."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from inventra_ai.data_engineering.config import SourceType

Grain = Literal["day", "week", "month"]
Basis = Literal["sales", "receipts"]
ChartType = Literal[
    "line",
    "bar",
    "stacked-bar",
    "donut",
    "histogram",
    "box",
    "correlation",
    "abc-pareto",
    "abc-xyz",
    "expiry-timeline",
]
ReportType = Literal[
    "executive",
    "sales",
    "inventory",
    "expiry",
    "supplier",
    "procurement",
    "abc-xyz",
    "slow-moving",
    "dead-stock",
]
StatField = Literal[
    "demand", "fulfilled", "physical", "eligible", "lead_time", "movement"
]


class Filters(BaseModel):
    source_type: SourceType
    date_from: date | None = None
    date_to: date | None = None
    product_id: UUID | None = None
    category_id: UUID | None = None
    warehouse_id: UUID | None = None
    supplier_id: UUID | None = None
    currency: str | None = Field(None, pattern=r"^[A-Z]{3}$")
    grain: Grain = "day"
    basis: Basis = "sales"
    field: StatField = "demand"
    page: int = Field(1, ge=1, le=10000)
    page_size: int = Field(50, ge=1, le=200)
    training_only: bool = False


class Freshness(BaseModel):
    status: Literal["fresh", "stale", "unavailable"]
    last_success_at: datetime | None = None
    observed_through: date | None = None
    run_id: UUID | None = None
    schema_version: str | None = None
    source_identity: str | None = None
    failed_quality_checks: dict[str, int] = Field(default_factory=dict)


JsonObject = dict[str, JsonValue]


class PageData(BaseModel):
    model_config = ConfigDict(extra="allow")

    items: list[JsonObject]
    total: int
    page: int
    page_size: int
    total_pages: int


class KPIData(BaseModel):
    sales_values: list[JsonObject]
    receipt_values: list[JsonObject]
    sales_quantities: list[JsonObject]
    procurement_quantities: list[JsonObject]
    stock: list[JsonObject]
    expiry: list[JsonObject]
    stockouts: list[JsonObject]
    coverage: list[JsonObject]
    delivery: list[JsonObject]
    snapshot_availability: Literal["available", "unavailable"]
    inventory_snapshot_date: date | None


class DashboardData(BaseModel):
    kpis: KPIData
    sales_trend: list[JsonObject]
    inventory_distribution: list[JsonObject]
    expiry_exposure: list[JsonObject]
    procurement_trend: list[JsonObject]
    supplier_performance: list[JsonObject]
    abc_xyz_summary: dict[str, int]
    stock_inactivity_summary: dict[str, int]
    series_point_limit: int


class FigureData(BaseModel):
    data: list[JsonObject]
    layout: JsonObject


class ChartData(BaseModel):
    figure: FigureData


class EDAData(BaseModel):
    dataset_id: UUID
    dataset_name: str
    version: str
    source_type: SourceType
    sha256: str
    dataset_run_id: UUID
    dataset_source_identity: str | None
    split_counts: dict[str, int]
    analysis_scope: Literal["training_partition", "full_exploration"]
    rows: int
    columns: dict[str, str]
    missing_counts: dict[str, int]
    duplicate_rows: int
    date_range: list[date] | None
    observed_dates: int
    categorical_distributions: dict[str, dict[str, int]]
    numeric_by_group: list[JsonObject]
    target_distributions: JsonObject
    quality_status: str
    observations: list[str]


class Report(BaseModel):
    source_type: SourceType
    date_from: date
    date_to: date
    freshness: Freshness
    data: PageData | KPIData | DashboardData | ChartData | EDAData
