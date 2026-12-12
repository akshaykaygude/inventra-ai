"""Advisory inventory workflow adapters for existing application services."""

from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, insert, select, tuple_

from inventra_ai.agentic_ai.contracts.types import RunRequest
from inventra_ai.agentic_ai.state import tables as agents
from inventra_ai.analytics.config import read_config as analytics_config
from inventra_ai.analytics.repositories.queries import AnalyticsRepository
from inventra_ai.analytics.schemas import Filters
from inventra_ai.analytics.services.reporting import executive, wire
from inventra_ai.automation import tables as t
from inventra_ai.automation.notifications import (
    alert,
    alert_fingerprint,
    resolve_missing,
)
from inventra_ai.automation.workflows import integrations
from inventra_ai.ml.config import read_config as ml_config
from inventra_ai.ml.datasets.load import Unavailable
from inventra_ai.ml.inference.service import Subject
from inventra_ai.ml.monitoring.service import monitor
from inventra_ai.ml.registry.tables import model_deployments
from inventra_ai.models import ProductBatch, PurchaseOrder, PurchaseOrderItem
from inventra_ai.models.purchase_order import PurchaseStatus
from inventra_ai.repositories import inventory_report, order_reports
from inventra_ai.schemas.inventory import InventoryFilters, LowStockFilters
from inventra_ai.schemas.purchase_order import PurchaseOrderFilters
from inventra_ai.services.expiry import business_date


def execute(session, settings, workflow, payload, run_id, factory):
    workflow_id = workflow.identifier
    actor = session.scalar(select(t.runs.c.actor).where(t.runs.c.id == run_id))
    configured = settings.service_admin_owners.get(actor.removeprefix("service:"))
    owner = (
        actor
        if actor.startswith("admin:")
        else (f"admin:{configured}" if configured else None)
    )
    cap = min(settings.max_report_rows, 100)
    today = business_date(settings.business_timezone)
    if workflow_id == "WF-003":
        return integrations.replenishment(factory, settings, payload, owner, run_id)
    if workflow_id == "WF-006":
        return integrations.pipeline(session, settings, payload.source)
    if workflow_id in {"WF-005", "WF-007"}:
        family = "anomaly" if workflow_id == "WF-005" else "demand"
        status, result = integrations.inference(
            session, payload.source, family, payload.subjects, cap
        )
        review_started = False
        if workflow_id == "WF-005":
            for item in result.get("items", []):
                score = item["result"]
                if score.get("status") == "available" and score.get("review"):
                    entity = item["subject"].get("id")
                    if (
                        entity
                        and owner
                        and settings.anomaly_agent_review
                        and not review_started
                    ):
                        request = RunRequest(
                            source_type=payload.source.upper(),
                            workflow="anomaly_investigation",
                            question="Review movement and supporting evidence",
                            subject=Subject.model_validate(item["subject"]),
                        )
                        _, review = integrations.advisory(
                            factory,
                            settings,
                            request,
                            UUID(owner.split(":", 1)[1]),
                            f"{run_id}:anomaly",
                        )
                        result["advisory_review"] = review
                        review_started = True
                    if entity:
                        alert(
                            session,
                            settings,
                            run_id,
                            workflow_id,
                            payload.source,
                            "anomaly_review",
                            entity,
                            "WARNING",
                            {**item, "interpretation": "investigation recommended"},
                            owner,
                        )
        return status, result
    if workflow_id == "WF-010":
        return approvals(session, settings, payload.source, run_id, workflow_id, cap)
    if workflow_id == "WF-008":
        return report(session, factory, settings, payload, run_id, owner)
    if workflow_id == "WF-009":
        return drift(session, settings, payload.source, run_id, workflow_id, cap, owner)
    if payload.source != "operational":
        return "SKIPPED", {"reason": "source_adapter_unavailable"}
    if workflow_id == "WF-001":
        rows, total = inventory_report.low_stock(
            session,
            today,
            LowStockFilters(
                page_size=cap,
                product_id=payload.product_id,
                warehouse_id=payload.warehouse_id,
            ),
        )
        inbound = incoming_quantities(session, rows)
        results = [
            {
                **row,
                "blocked_quantity": row["physical_quantity"] - row["eligible_quantity"],
                "incoming_quantity": inbound.get(
                    (row["product_id"], row["warehouse_id"], row["unit_of_measure"]), 0
                ),
            }
            for row in rows
        ]
        items = [(str(row["policy_id"]), "WARNING", row) for row in results]
    elif workflow_id == "WF-002":
        rows, total = inventory_report.expiry_exposure(
            session,
            today,
            InventoryFilters(
                page_size=cap,
                product_id=payload.product_id,
                warehouse_id=payload.warehouse_id,
            ),
        )
        batches = {
            batch.id: batch
            for batch in session.scalars(
                select(ProductBatch).where(
                    ProductBatch.id.in_(
                        {row["batch_id"] for row in rows if row["batch_id"]}
                    )
                )
            )
        }
        items = []
        for row in rows:
            batch = batches.get(row["batch_id"])
            if batch is None:
                continue
            status = row["expiry_status"]
            severity = {"EXPIRED": "CRITICAL", "CRITICAL": "HIGH"}.get(
                status, "WARNING"
            )
            items.append(
                (
                    f"{batch.id}:{row['warehouse_id']}",
                    severity,
                    {
                        **row,
                        "batch_number": batch.batch_number,
                        "expiry_date": batch.expiry_date,
                        "lifecycle_status": batch.lifecycle_status,
                    },
                )
            )
    elif workflow_id == "WF-004":
        items = overdue_orders(session, today, cap + 1)
        total = len(items)
        items = items[:cap]
    else:
        return "SKIPPED", {"reason": "workflow_adapter_unavailable"}
    results = []
    for entity, severity, row in items:
        details = jsonable_encoder(row)
        alert_id, notified = alert(
            session,
            settings,
            run_id,
            workflow_id,
            payload.source,
            workflow_id,
            entity,
            severity,
            details,
            owner,
        )
        results.append({**details, "alert_id": str(alert_id), "notified": notified})
    status = (
        "PARTIAL" if total > len(results) or workflow_id == "WF-004" else "COMPLETED"
    )
    if (
        workflow_id in {"WF-001", "WF-002"}
        and status == "COMPLETED"
        and payload.product_id is None
        and payload.warehouse_id is None
    ):
        resolve_missing(
            session,
            run_id,
            workflow_id,
            payload.source,
            actor,
            [
                alert_fingerprint(
                    workflow_id, payload.source, workflow_id, entity, owner
                )
                for entity, _, _ in items
            ],
        )
    result = {"items": results, "total": total}
    if workflow_id == "WF-004":
        historical, historical_total = order_reports.supplier_performance(
            session, PurchaseOrderFilters(page_size=cap)
        )
        _, predictions = integrations.inference(
            session, payload.source, "supplier-delay", payload.subjects, cap
        )
        result.update(
            observed_overdue=True,
            historical=jsonable_encoder(historical),
            historical_total=historical_total,
            delay_predictions=predictions,
        )
    return status, result


def incoming_quantities(session, rows):
    keys = {(r["product_id"], r["warehouse_id"], r["unit_of_measure"]) for r in rows}
    if not keys:
        return {}
    po, item = PurchaseOrder, PurchaseOrderItem
    dimensions = (item.product_id, po.warehouse_id, item.unit_of_measure)
    return {
        (product, warehouse, unit): quantity
        for product, warehouse, unit, quantity in session.execute(
            select(
                *dimensions, func.sum(item.ordered_quantity - item.received_quantity)
            )
            .join(po, po.id == item.purchase_order_id)
            .where(
                po.status.in_(
                    [PurchaseStatus.CONFIRMED, PurchaseStatus.PARTIALLY_RECEIVED]
                ),
                tuple_(*dimensions).in_(keys),
            )
            .group_by(*dimensions)
        )
    }


def overdue_orders(session, today, cap):
    po, item = PurchaseOrder, PurchaseOrderItem
    rows = session.execute(
        select(
            po.id,
            po.supplier_id,
            po.expected_delivery_date,
            item.product_id,
            item.unit_of_measure,
            (item.ordered_quantity - item.received_quantity).label("outstanding"),
        )
        .join(item, item.purchase_order_id == po.id)
        .where(
            po.expected_delivery_date < today,
            po.status.in_(
                [PurchaseStatus.CONFIRMED, PurchaseStatus.PARTIALLY_RECEIVED]
            ),
            item.received_quantity < item.ordered_quantity,
        )
        .order_by(po.expected_delivery_date, po.id, item.id)
        .limit(cap)
    ).mappings()
    return [(f"{row['id']}:{row['product_id']}", "WARNING", dict(row)) for row in rows]


def approvals(session, settings, source, run_id, workflow_id, cap):
    c = agents.approvals.c
    rows = (
        session.execute(
            select(c.id, c.owner_id, c.recommendation_id, c.version, c.expires_at)
            .where(
                c.source_type == source.upper(),
                c.status == "pending",
                c.expires_at > func.now(),
            )
            .order_by(c.expires_at, c.id)
            .limit(cap + 1)
        )
        .mappings()
        .all()
    )
    notifications = 0
    for row in rows[:cap]:
        _, notified = alert(
            session,
            settings,
            run_id,
            workflow_id,
            source,
            "approval_pending",
            str(row["id"]),
            "INFO",
            jsonable_encoder(dict(row)),
            f"admin:{row['owner_id']}",
        )
        notifications += int(notified)
    return ("PARTIAL" if len(rows) > cap else "COMPLETED"), {
        "processed": min(cap, len(rows)),
        "alerts_due": notifications,
    }


def report(session, factory, settings, payload, run_id, owner):
    source = payload.source
    # Analytics configures an independent read-only, repeatable-read snapshot.
    with factory() as read_session:
        repo = AnalyticsRepository(
            read_session,
            Filters(source_type=source.upper()),
            analytics_config(settings.business_timezone),
        )
        contents = {
            "metrics": wire(executive(repo)),
            "source": source,
            "date_from": repo.start.isoformat(),
            "date_to": repo.end.isoformat(),
            "freshness": repo.freshness.model_dump(mode="json"),
            "summary_type": "deterministic",
        }
    if any(
        len(values) > settings.max_report_rows
        for values in contents["metrics"].values()
        if isinstance(values, list)
    ):
        return "SKIPPED", {"reason": "report_row_limit"}
    d = model_deployments.c
    active_families = set(
        session.scalars(
            select(d.family).where(
                d.source_type == source.upper(),
                d.status == "ACTIVE",
                d.ended_at.is_(None),
            )
        )
    )
    contents["model_availability"] = {
        family: "active_model" if family in active_families else "unavailable"
        for family in ("demand", "anomaly")
    }
    if owner:
        owner_id = UUID(owner.split(":", 1)[1])
        approvals = agents.approvals.c
        contents["pending_recommendations"] = session.scalar(
            select(func.count())
            .select_from(agents.approvals)
            .where(
                approvals.owner_id == owner_id,
                approvals.source_type == source.upper(),
                approvals.status == "pending",
                approvals.expires_at > func.now(),
            )
        )
        if settings.executive_agent_review:
            request = RunRequest(
                source_type=source.upper(),
                workflow="daily_review",
                question="Summarize the daily business review using available evidence",
                entity_id=payload.product_id,
                warehouse_id=payload.warehouse_id,
            )
            _, contents["advisory_review"] = integrations.advisory(
                factory,
                settings,
                request,
                owner_id,
                f"{run_id}:executive",
            )
    checksum = sha256(dumps(contents, sort_keys=True).encode()).hexdigest()
    report_id = uuid4()
    session.execute(
        insert(t.reports).values(
            id=report_id,
            run_id=run_id,
            source=source,
            kind="executive",
            checksum=checksum,
            contents=contents,
        )
    )
    return "PARTIAL", {
        "report_id": str(report_id),
        "availability": contents["model_availability"],
        "advisory_review": contents.get("advisory_review", {"status": "not_requested"}),
    }


def drift(session, settings, source, run_id, workflow_id, cap, owner):
    d = model_deployments.c
    models = session.scalars(
        select(d.model_id)
        .where(
            d.source_type == source.upper(), d.status == "ACTIVE", d.ended_at.is_(None)
        )
        .order_by(d.model_id)
        .limit(cap)
    ).all()
    if not models:
        return "SKIPPED", {"reason": "active_model_unavailable"}
    results = []
    config = ml_config()
    for model_id in models:
        try:
            data = jsonable_encoder(monitor(session, config, source.upper(), model_id))
        except (Unavailable, ImportError):
            results.append({"model_id": str(model_id), "status": "unavailable"})
            continue
        details = {"model_id": str(model_id), "monitoring": data}
        assessment = data["drift"]
        signals = [
            *assessment.get("numeric", {}).values(),
            *assessment.get("categorical", {}).values(),
            assessment.get("prediction", {}),
        ]
        if assessment["status"] == "available" and any(
            signal.get("drift") is True for signal in signals
        ):
            alert(
                session,
                settings,
                run_id,
                workflow_id,
                source,
                "feature_or_prediction_drift",
                str(model_id),
                "WARNING",
                details,
                owner,
            )
        results.append(details)
    return "COMPLETED", {"items": results}
