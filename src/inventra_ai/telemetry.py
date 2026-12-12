"""Opt-in, single-process internal metrics and redacted request logs."""

import json
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

from fastapi import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.agentic_ai.state.tables import runs as agents
from inventra_ai.automation.tables import runs as workflows
from inventra_ai.data_engineering.contracts.analytics import pipeline_runs
from inventra_ai.ml.registry.tables import model_monitoring_results as reports

correlation = ContextVar("correlation", default=None)


def record(event, severity="INFO", **fields):
    print(
        json.dumps(
            dict(
                timestamp=datetime.now(UTC).isoformat(),
                service="api",
                severity=severity,
                request_id=correlation.get(),
                event=event,
                **fields,
            )
        ),
        flush=True,
    )


def instrument(app):
    registry = CollectorRegistry()
    requests = Counter(
        "inventra_http", "HTTP requests", ["group", "status"], registry=registry
    )
    latency = Histogram(
        "inventra_duration_seconds",
        "HTTP response latency",
        ["group"],
        registry=registry,
    )
    db = Gauge("inventra_database_up", "Database probe", registry=registry)
    runs = Gauge(
        "inventra_runs", "Runs in the last hour", ["kind", "outcome"], registry=registry
    )
    integrity = Gauge(
        "inventra_integrity_failures",
        "Failed model probes in last hour",
        registry=registry,
    )
    freshness = Gauge(
        "inventra_publication_timestamp_seconds",
        "Latest successful pipeline",
        ["source"],
        registry=registry,
    )

    @app.middleware("http")
    async def observe(request, call_next):
        token = correlation.set(uuid4().hex)
        start = monotonic()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = correlation.get()
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", "")
            group = "prediction" if "/ml/predict/" in route else "api"
            requests.labels(group, str(status // 100) + "xx").inc()
            latency.labels(group).observe(monotonic() - start)
            record(
                "response",
                "ERROR" if status >= 500 else "INFO",
                status=status,
                group=group,
            )
            correlation.reset(token)

    @app.get("/metrics", include_in_schema=False)
    def scrape():
        factory = app.state.db_session_factory
        since = datetime.now(UTC) - timedelta(hours=1)
        db.set(0)
        if factory:
            try:
                with factory() as session:
                    session.execute(text("SET LOCAL statement_timeout = '1s'"))
                    session.execute(text("SELECT 1"))
                    db.set(1)
                    for kind, table, date in (
                        ("automation", workflows, workflows.c.created_at),
                        ("agent", agents, agents.c.created_at),
                        ("pipeline", pipeline_runs, pipeline_runs.c.started_at),
                    ):
                        counts = dict(
                            session.execute(
                                select(table.c.status, func.count())
                                .where(date >= since)
                                .group_by(table.c.status)
                            ).all()
                        )
                        runs.labels(kind, "total").set(sum(counts.values()))
                        runs.labels(kind, "failed").set(counts.get("FAILED", 0))
                    integrity.set(
                        session.scalar(
                            select(func.count()).where(
                                reports.c.created_at >= since,
                                reports.c.results["summary"][
                                    "artifact_integrity"
                                ].as_string()
                                == "failed",
                            )
                        )
                    )
                    c = pipeline_runs.c
                    for source in ("SYNTHETIC", "OPERATIONAL"):
                        last = session.scalar(
                            select(func.max(c.completed_at)).where(
                                c.source_type == source, c.status == "SUCCESS"
                            )
                        )
                        freshness.labels(source).set(last.timestamp() if last else 0)
            except SQLAlchemyError:
                record("metrics_query_failed", "WARNING")
                return Response(
                    generate_latest(registry),
                    status_code=503,
                    media_type=CONTENT_TYPE_LATEST,
                )
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
