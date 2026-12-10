"""Read-only, paginated operational telemetry."""

from sqlalchemy import func, select

from inventra_ai.data_engineering.contracts import analytics as a


def page(session, table, filters, *, scope=None, order=None):
    query = select(table)
    if scope is not None:
        query = query.where(scope)
    for field in ("source_type", "status", "dataset_name", "pipeline_name", "severity"):
        value = getattr(filters, field, None)
        if value is not None and field in table.c:
            query = query.where(table.c[field] == value)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    ordering = (table.c.id,) if order is None else (table.c[order].desc(), table.c.id)
    rows = (
        session.execute(
            query.order_by(*ordering)
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        .mappings()
        .all()
    )
    items = [dict(row) for row in rows]
    if table is a.pipeline_runs:
        items = [run_view(row) for row in items]
    return {
        "items": items,
        "total": total,
        "page": filters.page,
        "page_size": filters.page_size,
        "total_pages": (total + filters.page_size - 1) // filters.page_size,
    }


def run_view(row):
    row = dict(row)
    complete = row["completed_at"]
    row["duration_seconds"] = (
        (complete - row["started_at"]).total_seconds() if complete else None
    )
    return row


def detail(session, table, identifier):
    row = (
        session.execute(select(table).where(table.c.id == identifier))
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return run_view(row) if table is a.pipeline_runs else dict(row)


def summary(session):
    runs = session.execute(
        select(a.pipeline_runs.c.source_type, a.pipeline_runs.c.status, func.count())
        .group_by(a.pipeline_runs.c.source_type, a.pipeline_runs.c.status)
        .order_by(a.pipeline_runs.c.source_type, a.pipeline_runs.c.status)
    )
    statuses = [
        {"source_type": source, "status": status, "count": count}
        for source, status, count in runs
    ]
    quality = session.execute(
        select(a.data_quality_results.c.severity, func.count())
        .where(~a.data_quality_results.c.passed)
        .group_by(a.data_quality_results.c.severity)
    )
    return {
        "run_counts": statuses,
        "dataset_count": session.scalar(
            select(func.count()).select_from(a.dataset_versions)
        ),
        "failed_quality_checks": dict(quality.all()),
    }


def pipelines(session):
    rows = session.execute(
        select(
            a.pipeline_runs.c.pipeline_name,
            a.pipeline_runs.c.source_type,
            func.max(a.pipeline_runs.c.started_at).label("last_started_at"),
            func.count().label("run_count"),
        )
        .group_by(
            a.pipeline_runs.c.pipeline_name,
            a.pipeline_runs.c.source_type,
        )
        .order_by(a.pipeline_runs.c.source_type, a.pipeline_runs.c.pipeline_name)
    )
    return {"pipelines": [dict(row) for row in rows.mappings()]}
