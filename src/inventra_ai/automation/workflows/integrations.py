"""Adapters for pipeline, inference, and advisory graph workflows."""

from uuid import UUID

from fastapi.encoders import jsonable_encoder

from inventra_ai.agentic_ai import config as agents_config
from inventra_ai.agentic_ai.contracts.types import RunRequest
from inventra_ai.agentic_ai.services import runs
from inventra_ai.data_engineering.config import read_config
from inventra_ai.data_engineering.pipelines.run import PipelineBusy, PipelineFailed, run
from inventra_ai.db.session import create_db_engine
from inventra_ai.ml.config import read_config as ml_config
from inventra_ai.ml.datasets.load import Unavailable
from inventra_ai.ml.inference.service import BatchRequest, predict
from inventra_ai.services.catalog import CatalogNotFound


def inference(session, source, family, subjects, maximum):
    if not subjects:
        return "SKIPPED", {"reason": "prediction_subjects_required"}
    config = ml_config()
    if len(subjects) > min(maximum, config.max_batch_rows):
        return "SKIPPED", {"reason": "prediction_batch_limit"}
    try:
        result = predict(
            session,
            config,
            BatchRequest(
                source_type=source.upper(),
                family=family,
                subjects=subjects,
            ),
        )
    except (Unavailable, CatalogNotFound, ImportError):
        return "SKIPPED", {"reason": "eligible_prediction_unavailable"}
    failures = result["summary"]["failures"]
    status = "COMPLETED" if failures == 0 else "PARTIAL"
    return status, jsonable_encoder(result)


def pipeline(session, settings, source):
    if source != "operational" or settings.pipeline_source_url is None:
        return "SKIPPED", {"reason": "approved_pipeline_source_unavailable"}
    from inventra_ai.core.config import Settings

    source_engine = create_db_engine(
        Settings(database_url=settings.pipeline_source_url)
    )
    try:
        result = run(
            session.get_bind(),
            read_config(settings.pipeline_config_path),
            source.upper(),
            source_engine=source_engine,
            incremental=True,
            timezone_name=settings.business_timezone,
        )
    except PipelineBusy:
        return "SKIPPED", {"reason": "pipeline_busy"}
    except PipelineFailed:
        return "FAILED", {"reason": "pipeline_failed"}
    finally:
        source_engine.dispose()
    return "COMPLETED", jsonable_encoder(result)


def replenishment(factory, settings, payload, owner, run_id):
    if owner is None:
        service_admin = settings.replenishment_admin_id
        if service_admin is None:
            return "SKIPPED", {"reason": "review_owner_unavailable"}
    else:
        service_admin = UUID(owner.split(":", 1)[1])
    if payload.product_id is None or payload.warehouse_id is None:
        return "SKIPPED", {"reason": "replenishment_scope_required"}
    config = agents_config.settings()
    request = RunRequest(
        source_type=payload.source.upper(),
        workflow="replenishment",
        question="Review replenishment requirements for human approval",
        entity_id=payload.product_id,
        warehouse_id=payload.warehouse_id,
    )
    record, fresh = runs.reserve(
        factory, service_admin, request, f"automation:{run_id}", config
    )
    if fresh or record["status"] in {"PENDING", "RUNNING"}:
        record = runs.run_graph(
            factory,
            factory.kw["bind"],
            service_admin,
            payload.source.upper(),
            record["id"],
            config,
            settings.business_timezone,
        )
    status = {
        "WAITING_FOR_APPROVAL": "COMPLETED",
        "COMPLETED": "COMPLETED",
        "PARTIAL": "PARTIAL",
        "FAILED": "FAILED",
    }.get(record["status"], "PARTIAL")
    return status, {"agent_run_id": str(record["id"]), "agent_status": record["status"]}
