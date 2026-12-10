"""Admin-only pipeline status and dataset metadata endpoints."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.data_engineering.config import SourceType
from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.data_engineering.monitoring import queries
from inventra_ai.db.session import db_session
from inventra_ai.schemas.product_batch import BatchPage
from inventra_ai.services.catalog import CatalogNotFound

router = APIRouter(
    prefix="/data-engineering",
    tags=["data engineering"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


class RunFilters(BatchPage):
    source_type: SourceType | None = None
    status: Literal["RUNNING", "SUCCESS", "FAILED", "ABANDONED"] | None = None
    pipeline_name: Literal["full", "incremental"] | None = None


class DatasetFilters(BatchPage):
    source_type: SourceType | None = None
    dataset_name: (
        Literal[
            "demand_forecasting",
            "expiry_risk",
            "supplier_performance",
            "inventory_anomaly",
        ]
        | None
    ) = None


class QualityFilters(BatchPage):
    severity: Literal["CRITICAL", "WARNING"] | None = None


def _detail(session, table, identifier):
    row = queries.detail(session, table, identifier)
    if row is None:
        raise CatalogNotFound("Pipeline metadata not found")
    return row


@router.get("/pipelines")
def pipelines(request: Request):
    with db_session(request) as session:
        return queries.pipelines(session)


@router.get("/runs")
def runs(request: Request, filters: Annotated[RunFilters, Query()]):
    with db_session(request) as session:
        return queries.page(session, a.pipeline_runs, filters, order="started_at")


@router.get("/runs/{run_id}")
def run_detail(request: Request, run_id: UUID):
    with db_session(request) as session:
        return _detail(session, a.pipeline_runs, run_id)


@router.get("/runs/{run_id}/quality")
def quality(
    request: Request, run_id: UUID, filters: Annotated[QualityFilters, Query()]
):
    with db_session(request) as session:
        _detail(session, a.pipeline_runs, run_id)
        return queries.page(
            session,
            a.data_quality_results,
            filters,
            scope=a.data_quality_results.c.run_id == run_id,
        )


@router.get("/datasets")
def datasets(request: Request, filters: Annotated[DatasetFilters, Query()]):
    with db_session(request) as session:
        return queries.page(session, a.dataset_versions, filters, order="created_at")


@router.get("/datasets/{dataset_id}")
def dataset_detail(request: Request, dataset_id: UUID):
    with db_session(request) as session:
        return _detail(session, a.dataset_versions, dataset_id)


@router.get("/summary")
def summary(request: Request):
    with db_session(request) as session:
        return queries.summary(session)
