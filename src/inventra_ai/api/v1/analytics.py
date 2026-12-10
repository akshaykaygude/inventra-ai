"""Authenticated business intelligence and exports."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import ValidationError

from inventra_ai.analytics.config import read_config
from inventra_ai.analytics.reports.export import export
from inventra_ai.analytics.repositories.queries import AnalyticsRepository
from inventra_ai.analytics.schemas import ChartType, Filters, Report, ReportType
from inventra_ai.analytics.services.reporting import (
    run_chart,
    run_eda,
    run_report,
    wire,
)
from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import DatabaseUnavailable, db_session

router = APIRouter(
    prefix="/analytics",
    tags=["analytics"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)

REPORT_PATHS = (
    "dashboard",
    "kpis",
    "sales/summary",
    "sales/trends",
    "sales/products",
    "inventory/summary",
    "inventory/trends",
    "inventory/stockouts",
    "expiry/summary",
    "expiry/calendar",
    "procurement/summary",
    "procurement/trends",
    "suppliers/performance",
    "warehouses/performance",
    "stock-movements/summary",
    "segmentation/abc",
    "segmentation/xyz",
    "segmentation/abc-xyz",
    "inventory/slow-moving",
    "inventory/dead-stock",
    "statistics",
)


def settings(request):
    try:
        return read_config(request.app.state.settings.business_timezone)
    except (OSError, ValidationError, ValueError):
        raise DatabaseUnavailable("Analytics configuration unavailable") from None


def report_response(repo, data):
    return Report(
        source_type=repo.source,
        date_from=repo.start,
        date_to=repo.end,
        freshness=repo.freshness,
        data=wire(data),
    )


def report_endpoint(path):
    def endpoint(request: Request, filters: Annotated[Filters, Query()]) -> Report:
        config = settings(request)
        if (
            path in {"inventory/slow-moving", "inventory/dead-stock"}
            and filters.date_from is None
        ):
            config = config.model_copy(
                update={
                    "default_days": min(
                        config.max_days, max(config.default_days, config.dead_days)
                    )
                }
            )
        with db_session(request) as session:
            repo = AnalyticsRepository(session, filters, config)
            return report_response(repo, run_report(repo, path))

    return endpoint


for report_path in REPORT_PATHS:
    operation = "analytics_" + report_path.replace("/", "_").replace("-", "_")
    router.add_api_route(
        "/" + report_path,
        report_endpoint(report_path),
        methods=["GET"],
        name=operation,
        operation_id=operation,
    )


@router.get("/eda/{dataset_id}")
def eda(
    request: Request, dataset_id: UUID, filters: Annotated[Filters, Query()]
) -> Report:
    with db_session(request) as session:
        repo = AnalyticsRepository(session, filters, settings(request))
        return report_response(repo, run_eda(repo, dataset_id))


@router.get("/charts/{chart_type}")
def charts(
    request: Request, chart_type: ChartType, filters: Annotated[Filters, Query()]
) -> Report:
    with db_session(request) as session:
        repo = AnalyticsRepository(session, filters, settings(request))
        return report_response(repo, run_chart(repo, chart_type))


@router.get("/reports/{report_type}/export")
def reports(
    request: Request,
    report_type: ReportType,
    filters: Annotated[Filters, Query()],
    format: Literal["csv", "xlsx"] = "csv",
) -> Response:
    config = settings(request)
    if report_type in {"slow-moving", "dead-stock"} and filters.date_from is None:
        config = config.model_copy(
            update={
                "default_days": min(
                    config.max_days, max(config.default_days, config.dead_days)
                )
            }
        )
    with db_session(request) as session:
        repo = AnalyticsRepository(session, filters, config)
        content, mime = export(repo, report_type, format)
        filename = (
            f"{report_type}-{repo.source.lower()}-{repo.end.isoformat()}.{format}"
        )
    return Response(
        content,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
