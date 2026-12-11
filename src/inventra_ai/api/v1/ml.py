"""Active-Admin model registry, prediction and monitoring endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import DatabaseUnavailable, db_session
from inventra_ai.ml.config import Family, Source, read_config
from inventra_ai.ml.datasets.load import Unavailable
from inventra_ai.ml.inference.service import BatchRequest, PredictionRequest, predict
from inventra_ai.ml.registry.service import transition
from inventra_ai.ml.registry.tables import (
    model_evaluations,
    model_monitoring_results,
    model_versions,
    prediction_runs,
    predictions,
    training_runs,
)
from inventra_ai.models import Admin

router = APIRouter(
    prefix="/ml",
    tags=["ml"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)
Actor = Annotated[Admin, Depends(require_active_admin)]
Size = Annotated[int, Query(ge=1, le=200)]
Page = Annotated[int, Query(ge=1, le=10_000)]
M = model_versions.c
T = training_runs.c
R = prediction_runs.c
P = predictions.c


def configuration():
    try:
        return read_config()
    except (ValueError, OSError):
        raise DatabaseUnavailable("ML configuration unavailable") from None


def unavailable(error):
    return HTTPException(
        status_code=409, detail={"status": "unavailable", "reason": str(error)}
    )


def model_view(row):
    return {key: value for key, value in row.items() if key != "contract"} | {
        "contract": {
            key: value
            for key, value in row["contract"].items()
            if key not in {"configuration", "dependencies", "preprocessing"}
        }
    }


def training_view(row):
    return {key: value for key, value in row.items() if key != "configuration"}


def listing(session, query, table, page, page_size, present=dict):
    query = (
        query.order_by(table.c.created_at.desc(), table.c.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "page": page,
        "page_size": page_size,
        "items": [present(row) for row in session.execute(query).mappings()],
    }


def item(session, query, present=dict):
    row = session.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(
            status_code=404, detail="ML record not found for this source"
        )
    return present(row)


@router.get("/summary")
def summary(request: Request, source_type: Source):
    from sqlalchemy import func

    with db_session(request) as session:
        groups = session.execute(
            select(M.family, func.count())
            .where(M.source_type == source_type)
            .group_by(M.family)
        ).all()
        return {
            "source_type": source_type,
            "model_counts": dict(groups),
            "advisory": True,
        }


@router.get("/models")
def models(
    request: Request,
    source_type: Source,
    family: Family | None = None,
    page: Page = 1,
    page_size: Size = 25,
):
    query = select(model_versions).where(M.source_type == source_type)
    if family:
        query = query.where(M.family == family)
    with db_session(request) as session:
        return listing(session, query, model_versions, page, page_size, model_view)


@router.get("/models/{model_id}")
def model(request: Request, model_id: UUID, source_type: Source):
    with db_session(request) as session:
        return item(
            session,
            select(model_versions).where(
                M.id == model_id, M.source_type == source_type
            ),
            model_view,
        )


@router.get("/models/{model_id}/metrics")
def model_metrics(request: Request, model_id: UUID, source_type: Source):
    columns = model_evaluations.c
    with db_session(request) as session:
        return {
            "items": list(
                session.execute(
                    select(model_evaluations)
                    .join(model_versions, columns.model_id == M.id)
                    .where(M.id == model_id, M.source_type == source_type)
                    .order_by(columns.partition)
                ).mappings()
            )
        }


@router.get("/models/{model_id}/importance")
def model_importance(request: Request, model_id: UUID, source_type: Source):
    with db_session(request) as session:
        report = item(
            session,
            select(T.result)
            .join(model_versions, M.training_run_id == T.id)
            .where(M.id == model_id, M.source_type == source_type),
        )
        return report["result"].get("importance", {"status": "unavailable"})


@router.get("/models/{model_id}/versions")
def model_history(
    request: Request,
    model_id: UUID,
    source_type: Source,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        record = item(
            session,
            select(M.family).where(M.id == model_id, M.source_type == source_type),
        )
        return listing(
            session,
            select(model_versions).where(
                M.family == record["family"], M.source_type == source_type
            ),
            model_versions,
            page,
            page_size,
            model_view,
        )


def change(request, source, model_id, admin, status):
    try:
        with db_session(request) as session:
            row = transition(
                session, configuration(), source, model_id, status, admin.id
            )
            session.commit()
            return {"status": status, "model": model_view(row)}
    except Unavailable as error:
        raise unavailable(error) from None


@router.post("/models/{model_id}/activate")
def activate(request: Request, model_id: UUID, source_type: Source, admin: Actor):
    return change(request, source_type, model_id, admin, "ACTIVE")


@router.post("/models/{model_id}/retire")
def retire(request: Request, model_id: UUID, source_type: Source, admin: Actor):
    return change(request, source_type, model_id, admin, "RETIRED")


@router.get("/training-runs")
def trainings(
    request: Request, source_type: Source, page: Page = 1, page_size: Size = 25
):
    with db_session(request) as session:
        return listing(
            session,
            select(training_runs).where(T.source_type == source_type),
            training_runs,
            page,
            page_size,
            training_view,
        )


@router.get("/training-runs/{run_id}")
def training(request: Request, run_id: UUID, source_type: Source):
    with db_session(request) as session:
        return item(
            session,
            select(training_runs).where(T.id == run_id, T.source_type == source_type),
            training_view,
        )


@router.get("/model-comparison")
def comparison(
    request: Request,
    source_type: Source,
    family: Family,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        return listing(
            session,
            select(training_runs).where(
                T.source_type == source_type,
                T.family == family,
                T.status == "SUCCEEDED",
            ),
            training_runs,
            page,
            page_size,
            training_view,
        )


@router.post("/predict/batch")
def batch(request: Request, payload: BatchRequest, admin: Actor):
    try:
        with db_session(request) as session:
            response = predict(session, configuration(), payload, admin.id)
            session.commit()
            return response
    except ImportError:
        raise DatabaseUnavailable("ML inference dependencies unavailable") from None
    except Unavailable as error:
        raise unavailable(error) from None


def single(family):
    def endpoint(request: Request, payload: PredictionRequest, admin: Actor):
        return batch(
            request,
            BatchRequest(
                source_type=payload.source_type,
                family=family,
                model_id=payload.model_id,
                subjects=[payload.subject],
            ),
            admin,
        )

    return endpoint


for family in ("demand", "expiry-risk", "supplier-delay", "anomaly"):
    router.add_api_route(
        "/predict/" + family,
        single(family),
        methods=["POST"],
        name="predict_" + family.replace("-", "_"),
    )


@router.get("/predictions")
def history(
    request: Request, source_type: Source, page: Page = 1, page_size: Size = 25
):
    with db_session(request) as session:
        query = (
            select(predictions)
            .join(prediction_runs, P.run_id == R.id)
            .join(model_versions, R.model_id == M.id)
            .where(M.source_type == source_type)
        )
        return listing(session, query, predictions, page, page_size)


@router.get("/predictions/{prediction_id}")
def prediction(request: Request, prediction_id: UUID, source_type: Source):
    with db_session(request) as session:
        return item(
            session,
            select(predictions)
            .join(prediction_runs, P.run_id == R.id)
            .join(model_versions, R.model_id == M.id)
            .where(P.id == prediction_id, M.source_type == source_type),
        )


@router.get("/prediction-runs")
def runs(request: Request, source_type: Source, page: Page = 1, page_size: Size = 25):
    with db_session(request) as session:
        query = (
            select(prediction_runs)
            .join(model_versions, R.model_id == M.id)
            .where(M.source_type == source_type)
        )
        return listing(session, query, prediction_runs, page, page_size)


@router.get("/prediction-runs/{run_id}")
def run(request: Request, run_id: UUID, source_type: Source):
    with db_session(request) as session:
        return item(
            session,
            select(prediction_runs)
            .join(model_versions, R.model_id == M.id)
            .where(R.id == run_id, M.source_type == source_type),
        )


def monitoring(section):
    def endpoint(
        request: Request,
        source_type: Source,
        model_id: UUID | None = None,
        page: Page = 1,
        page_size: Size = 25,
    ):
        col = model_monitoring_results.c
        query = (
            select(model_monitoring_results)
            .join(model_versions, col.model_id == M.id)
            .where(M.source_type == source_type)
        )
        if model_id:
            query = query.where(M.id == model_id)
        with db_session(request) as session:
            return listing(
                session,
                query,
                model_monitoring_results,
                page,
                page_size,
                lambda row: {
                    "model_id": row["model_id"],
                    "created_at": row["created_at"],
                    "results": row["results"][section],
                },
            )

    return endpoint


for section in ("summary", "drift", "performance"):
    router.add_api_route(
        "/monitoring/" + section,
        monitoring(section),
        methods=["GET"],
        name="ml_monitoring_" + section,
    )
