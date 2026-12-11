"""Score approved, versioned point-in-time features and persist all outcomes."""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import insert, select

from inventra_ai.data_engineering.features.temporal import calendar, daily_windows
from inventra_ai.ml.config import Family, Source
from inventra_ai.ml.datasets.load import Unavailable, eligible, load_dataset
from inventra_ai.ml.registry.artifacts import load
from inventra_ai.ml.registry.service import active_model, get_model
from inventra_ai.ml.registry.tables import (
    model_deployments,
    prediction_runs,
    predictions,
)


class Subject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    product_id: UUID | None = None
    warehouse_id: UUID | None = None
    batch_id: UUID | None = None
    supplier_id: UUID | None = None
    purchase_order_item_id: UUID | None = None
    id: UUID | None = None
    unit_of_measure: str | None = Field(default=None, max_length=30)
    horizon: int = Field(default=1, ge=1, le=30)


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_type: Source
    model_id: UUID | None = None
    subject: Subject


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_type: Source
    family: Family
    model_id: UUID | None = None
    subjects: list[Subject] = Field(min_length=1, max_length=1000)


def next_demand_row(rows, day):
    if rows.empty or rows.date.max() != day - timedelta(days=1):
        return rows.iloc[:0]
    scope = ["product_id", "warehouse_id", "unit_of_measure"]
    history = rows.sort_values("date").tail(30)[
        ["date", *scope, "confirmed_demand_quantity"]
    ]
    history = history.assign(
        confirmed_demand_quantity=history.confirmed_demand_quantity.astype(float)
    )
    future = history.iloc[[-1]].assign(date=day, confirmed_demand_quantity=float("nan"))
    window = daily_windows(
        pd.concat([history, future], ignore_index=True),
        scope,
        "confirmed_demand_quantity",
    )
    return calendar(window, "date").iloc[[-1]]


def resolve(rows, contract, subject, family):
    query = subject.model_dump(mode="json", exclude_none=True)
    if family == "demand" and subject.horizon != 1:
        raise Unavailable("Only one-day demand horizons are supported")
    missing = set(contract.subject) - set(query)
    if missing:
        raise Unavailable("Required prediction identifiers are missing")
    mask = pd.Series(True, index=rows.index)
    for field, value in query.items():
        if field in {"date", "horizon"}:
            continue
        if field not in rows:
            raise Unavailable("Unsupported identifier for this model family")
        mask &= rows[field].eq(value)
    scope = rows.loc[mask]
    selected = scope.loc[scope[contract.day].eq(subject.date)]
    if selected.empty and family == "demand" and scope.unit_of_measure.nunique() == 1:
        selected = next_demand_row(scope, subject.date)
    if len(selected) != 1:
        raise Unavailable("Prediction subject is unavailable or ambiguous")
    if eligible(selected, contract, supervised=False).empty:
        raise Unavailable("Required prediction-time feature history is unavailable")
    if family == "expiry-risk" and float(selected.iloc[0].days_until_expiry) < 0:
        raise Unavailable("Expiry-risk inference requires an unexpired snapshot")
    return selected


def predict(session, config, request, admin_id=None):
    from inventra_ai.ml.explainability.importance import local_explanation
    from inventra_ai.ml.training.run import scores

    if len(request.subjects) > config.max_batch_rows:
        raise Unavailable("Batch exceeds the configured limit")
    started = monotonic()
    source, family = request.source_type, request.family
    model = (
        get_model(session, source, request.model_id)
        if request.model_id
        else active_model(session, family, source)
    )
    if model["family"] != family:
        raise Unavailable("Model version does not serve this family")
    if request.model_id:
        deployment = model_deployments.c
        state = session.scalar(
            select(deployment.status)
            .where(deployment.model_id == model["id"])
            .order_by(deployment.created_at.desc(), deployment.id.desc())
            .limit(1)
        )
        if state != "ACTIVE":
            raise Unavailable("Explicit model version must be active")
    data = load_dataset(session, config, family, source)
    contract = data.contract
    metadata = model["contract"]
    if (
        metadata["schema_version"] != data.registration["schema_version"]
        or metadata["numeric"] != list(contract.numeric)
        or metadata["categorical"] != list(contract.categorical)
        or metadata.get("source_identity")
        != data.registration["manifest"]["provenance"].get("source_identity")
    ):
        raise Unavailable("Published features are incompatible with this model")
    now = datetime.now(UTC)
    manifest = data.registration["manifest"]
    if source == "OPERATIONAL" and (
        (now - data.registration["created_at"]).days >= config.max_publication_age_days
    ):
        raise Unavailable("Operational feature publication is stale")
    restored = load(config.model_root, model)
    neural = metadata.get("framework") == "pytorch"
    run_id = uuid4()
    payload = request.model_dump(mode="json")
    payload["model_id"] = str(model["id"])
    payload["dataset_id"] = str(data.registration["id"])
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()
    ).hexdigest()
    records = []
    for subject in request.subjects:
        provenance = {
            "source_type": source,
            "dataset_version": data.registration["version"],
            "checksum": data.registration["checksum"],
            "feature_date": subject.date.isoformat(),
            "publication_time": data.registration["created_at"].isoformat(),
            "schema_version": manifest["schema_version"],
        }
        try:
            rows = resolve(data.frame, contract, subject, family)
            began = monotonic()
            if neural:
                from inventra_ai.deep_learning.training.engine import output

                tensor = restored.prepare(contract, rows, frame=data.frame)
                score = float(output(restored.model, tensor)[0])
            else:
                score = float(scores(restored, contract, family, rows)[0])
            row = rows.iloc[0]
            numeric_missing = [key for key in contract.numeric if pd.isna(row[key])]
            provenance["missing_numeric_features"] = numeric_missing
            result = {
                "status": "available",
                "advisory": True,
                "model_id": str(model["id"]),
                "prediction_timestamp": now.isoformat(),
                "inference_seconds": monotonic() - began,
            }
            if family == "demand":
                result.update(
                    predicted_demand=score,
                    unit_of_measure=row.unit_of_measure,
                    forecast_date=subject.date.isoformat(),
                    horizon=1,
                    forecast_origin=(subject.date - timedelta(days=1)).isoformat(),
                )
            elif family == "supplier-delay":
                expected = row.expected_delivery_date
                result.update(
                    predicted_delay_days=score,
                    expected_delivery_date=expected.isoformat(),
                )
            elif family == "expiry-risk":
                result.update(
                    risk_score=score,
                    calibrated=False,
                    review=score >= metadata["threshold"],
                    risk_classification=(
                        "REVIEW" if score >= metadata["threshold"] else "STANDARD"
                    ),
                    expiry_date=row.expiry_date.isoformat(),
                    days_remaining=int(row.days_until_expiry),
                )
            else:
                result.update(
                    anomaly_score=score,
                    review=score >= metadata["threshold"],
                    threshold=metadata["threshold"],
                    movement_timestamp=row.movement_timestamp.isoformat(),
                )
            if neural and len(request.subjects) == 1:
                from inventra_ai.deep_learning.explainability.contributions import (
                    explain,
                )

                result["explanation"] = explain(restored, contract, tensor)
            elif not neural and family in {"expiry-risk", "supplier-delay", "anomaly"}:
                result["explanation"] = local_explanation(restored, contract, rows)
        except Unavailable as error:
            result = {"status": "unavailable", "reason": str(error)}
        except (TypeError, ValueError, FloatingPointError):
            result = {
                "status": "unavailable",
                "reason": "Published features could not be scored",
            }
        records.append(
            dict(
                id=uuid4(),
                run_id=run_id,
                subject=subject.model_dump(mode="json"),
                provenance=provenance,
                result=result,
            )
        )
    failures = sum(row["result"]["status"] != "available" for row in records)
    summary = {
        "count": len(records),
        "failures": failures,
        "seconds": monotonic() - started,
    }
    session.execute(
        insert(prediction_runs).values(
            id=run_id,
            model_id=model["id"],
            dataset_id=data.registration["id"],
            admin_id=admin_id,
            fingerprint=fingerprint,
            summary=summary,
        )
    )
    session.execute(insert(predictions), records)
    return {
        "run_id": run_id,
        "fingerprint": fingerprint,
        "summary": summary,
        "items": records,
    }
