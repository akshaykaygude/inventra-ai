"""Active-Admin access to registered neural models and experiment results."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.api.v1.ml import Page, Size, item, listing, model_view
from inventra_ai.db.session import db_session
from inventra_ai.deep_learning.cli import ARCHITECTURES
from inventra_ai.ml.config import Source
from inventra_ai.ml.registry.tables import (
    model_monitoring_results,
    model_versions,
    training_runs,
)

router = APIRouter(
    prefix="/deep-learning",
    tags=["deep-learning"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)
M = model_versions.c
T = training_runs.c


class NeuralSummary(BaseModel):
    source_type: Source
    model_count: int
    advisory: bool = True


def scope(source):
    return (M.source_type == source, M.contract["framework"].astext == "pytorch")


@router.get("/summary", response_model=NeuralSummary)
def summary(request: Request, source_type: Source):
    with db_session(request) as session:
        count = session.scalar(
            select(func.count()).select_from(model_versions).where(*scope(source_type))
        )
        return NeuralSummary(source_type=source_type, model_count=count)


@router.get("/architectures")
def architectures(source_type: Source):
    return {"source_type": source_type, "architectures": ARCHITECTURES}


@router.get("/models")
def models(request: Request, source_type: Source, page: Page = 1, page_size: Size = 25):
    with db_session(request) as session:
        return listing(
            session,
            select(model_versions).where(*scope(source_type)),
            model_versions,
            page,
            page_size,
            model_view,
        )


@router.get("/models/{model_id}")
def model(request: Request, source_type: Source, model_id: UUID):
    with db_session(request) as session:
        return item(
            session,
            select(model_versions).where(*scope(source_type), M.id == model_id),
            model_view,
        )


def history(session, source, model_id):
    return item(
        session,
        select(T.result)
        .join(model_versions, M.training_run_id == T.id)
        .where(*scope(source), M.id == model_id),
    )["result"]


@router.get("/models/{model_id}/training-history")
def training_history(request: Request, source_type: Source, model_id: UUID):
    with db_session(request) as session:
        report = history(session, source_type, model_id)
        return {
            "mode": report["mode"],
            "epochs": report["selected"]["epochs"],
            "best_epoch": report["selected"]["best_epoch"],
        }


@router.get("/models/{model_id}/explainability")
def explainability(request: Request, source_type: Source, model_id: UUID):
    with db_session(request) as session:
        return history(session, source_type, model_id)["importance"]


def compact_comparison(record):
    result = record["result"]
    return {
        "id": record["id"],
        "family": record["family"],
        "mode": result["mode"],
        "preferred": result["preferred"],
        "dataset_version": result["dataset_version"],
        "comparison": [
            {
                key: entry.get(key)
                for key in (
                    "algorithm",
                    "framework",
                    "objective",
                    "seconds",
                    "parameters",
                    "status",
                )
            }
            for entry in result["comparison"]
        ],
    }


@router.get("/model-comparison")
def comparison(
    request: Request, source_type: Source, page: Page = 1, page_size: Size = 25
):
    query = select(training_runs).where(
        T.source_type == source_type,
        T.configuration["framework"].astext == "pytorch",
        T.status == "SUCCEEDED",
    )
    with db_session(request) as session:
        return listing(
            session, query, training_runs, page, page_size, compact_comparison
        )


@router.get("/monitoring")
def monitoring(
    request: Request,
    source_type: Source,
    model_id: UUID | None = None,
    page: Page = 1,
    page_size: Size = 25,
):
    table = model_monitoring_results
    query = (
        select(table)
        .join(model_versions, table.c.model_id == M.id)
        .where(*scope(source_type))
    )
    if model_id:
        query = query.where(M.id == model_id)
    with db_session(request) as session:
        return listing(session, query, table, page, page_size)
