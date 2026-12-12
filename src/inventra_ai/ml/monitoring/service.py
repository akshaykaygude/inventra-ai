"""Bounded source-scoped volume, outcome, and distribution monitoring."""

from datetime import UTC, datetime
from uuid import uuid4

import numpy as np
from scipy.stats import ks_2samp
from sqlalchemy import insert, select

from inventra_ai.ml.datasets.load import Unavailable, eligible, features, load_dataset
from inventra_ai.ml.inference.service import Subject, resolve
from inventra_ai.ml.registry.artifacts import verified_bytes
from inventra_ai.ml.registry.service import get_model
from inventra_ai.ml.registry.tables import (
    model_monitoring_results,
    prediction_runs,
    predictions,
)
from inventra_ai.ml.training.run import scores


def numerical_drift(reference, current, config):
    reference = np.asarray(reference, dtype=float)
    current = np.asarray(current, dtype=float)
    reference = reference[np.isfinite(reference)]
    current = current[np.isfinite(current)]
    if min(len(reference), len(current)) < config.min_drift_rows:
        return {"status": "insufficient_sample"}
    boundaries = np.unique(np.quantile(reference, np.linspace(0.1, 0.9, 9)))
    edges = np.r_[-np.inf, boundaries, np.inf]
    left, right = (
        np.histogram(values, edges)[0] + 0.5 for values in (reference, current)
    )
    left, right = left / left.sum(), right / right.sum()
    psi = float(np.sum((right - left) * np.log(right / left)))
    ks = float(ks_2samp(reference, current).statistic)
    return {
        "status": "available",
        "psi": psi,
        "ks": ks,
        "drift": psi >= config.psi_threshold or ks >= config.ks_threshold,
    }


def categorical_drift(reference, current, config):
    if min(len(reference), len(current)) < config.min_drift_rows:
        return {"status": "insufficient_sample"}
    left, right = (
        rows.fillna("(missing)").value_counts(normalize=True)
        for rows in (reference, current)
    )
    distances = left.subtract(right, fill_value=0).abs()
    value = float(distances.sum() / 2)
    return {
        "status": "available",
        "total_variation": value,
        "drift": value >= config.ks_threshold,
    }


def monitor(session, config, source, model_id):
    from inventra_ai.ml.registry.artifacts import load

    model = get_model(session, source, model_id)
    family = model["family"]
    prediction = predictions.c
    run = prediction_runs.c
    history = (
        session.execute(
            select(predictions)
            .join(prediction_runs, prediction.run_id == run.id)
            .where(run.model_id == model_id)
            .order_by(prediction.created_at.desc(), prediction.id)
            .limit(config.max_batch_rows)
        )
        .mappings()
        .all()
    )
    available = [row for row in history if row["result"]["status"] == "available"]
    summary = {
        "sample_size": len(history),
        "failures": len(history) - len(available),
        "failure_rate": (len(history) - len(available)) / len(history)
        if history
        else None,
        "mean_inference_seconds": float(
            np.mean([row["result"]["inference_seconds"] for row in available])
        )
        if available
        else None,
    }
    results = {
        "summary": summary,
        "drift": {"status": "unavailable"},
        "performance": {"status": "insufficient_sample", "verified_outcomes": 0},
    }
    try:
        verified_bytes(config.model_root, model)
        summary["artifact_integrity"] = "verified"
    except Unavailable:
        summary["artifact_integrity"] = "failed"
        return save(session, model_id, results)
    reference = load_dataset(
        session, config, family, source, model["contract"]["dataset_version"]
    )
    current = load_dataset(session, config, family, source)
    if reference.registration["manifest"]["provenance"].get(
        "source_identity"
    ) != current.registration["manifest"]["provenance"].get("source_identity"):
        raise Unavailable(
            "Monitoring publication belongs to a different source identity"
        )
    contract = current.contract
    age = (
        datetime.now(UTC) - current.registration["created_at"]
    ).total_seconds() / 86400
    summary.update(
        publication_age_days=age,
        publication_stale=age >= config.max_publication_age_days,
    )
    original = eligible(
        reference.frame.loc[reference.frame.split.eq("train")],
        contract,
        supervised=family != "anomaly",
    ).tail(config.max_batch_rows)
    latest = eligible(current.frame, contract, supervised=False).tail(
        config.max_batch_rows
    )
    old, new = features(original, contract), features(latest, contract)
    if len(new):
        summary["missing_numeric_rates"] = (
            new[list(contract.numeric)].isna().mean().to_dict()
        )
    restored = load(config.model_root, model)
    neural = model["contract"].get("framework") == "pytorch"

    def distribution(rows, frame):
        if neural:
            rows = restored.eligible_history(rows, frame)
            return restored.predict(contract, rows, frame=frame) if len(rows) else []
        return scores(restored, contract, family, rows) if len(rows) else []
    results["drift"] = {
        "status": "available"
        if min(len(old), len(new)) >= config.min_drift_rows
        else "insufficient_sample",
        "reference_version": reference.registration["version"],
        "current_version": current.registration["version"],
        "numeric": {
            key: numerical_drift(old[key], new[key], config) for key in contract.numeric
        },
        "categorical": {
            key: categorical_drift(old[key], new[key], config)
            for key in contract.categorical
        },
        "prediction": numerical_drift(
            distribution(original, reference.frame),
            distribution(latest, current.frame),
            config,
        ),
    }
    output = {
        "demand": "predicted_demand",
        "supplier-delay": "predicted_delay_days",
        "expiry-risk": "risk_score",
        "anomaly": "anomaly_score",
    }[family]
    aligned = []
    outcome_refs = []
    subjects = set()
    for row in available if family != "anomaly" or source == "SYNTHETIC" else ():
        try:
            matched = resolve(
                current.frame, contract, Subject.model_validate(row["subject"]), family
            )
        except Unavailable:
            continue
        known = eligible(matched, contract, supervised=True)
        if len(known):
            outcome_day = known.iloc[0][contract.target_end or contract.day]
            if source == "OPERATIONAL" and outcome_day <= row["created_at"].date():
                continue
            scope = tuple(
                known.iloc[0][key]
                for key in (contract.day, *contract.subject, "unit_of_measure")
            )
            if scope in subjects:
                continue
            subjects.add(scope)
            aligned.append(known.assign(_prediction=row["result"][output]))
            outcome_refs.append(
                {
                    "prediction_id": str(row["id"]),
                    "dataset_id": str(current.registration["id"]),
                    "outcome_date": outcome_day.isoformat(),
                }
            )
    if aligned:
        import pandas as pd

        cohort = pd.concat(aligned)
        results["performance"]["verified_outcomes"] = len(cohort)
        if len(cohort) >= config.min_drift_rows:
            from inventra_ai.ml.training.run import metrics

            results["performance"] = {
                "status": "available",
                "verified_outcomes": len(cohort),
                "metrics": metrics(
                    family,
                    contract,
                    cohort,
                    cohort._prediction,
                    model["contract"]["threshold"],
                    source,
                ),
            }
        results["performance"]["outcomes"] = outcome_refs
        results["performance"]["mode"] = (
            "synthetic_replay" if source == "SYNTHETIC" else "prospective"
        )
    from inventra_ai.ml.proposals import retraining

    recent = latest[contract.day] > reference.frame[contract.day].max()
    results["retraining_review"] = retraining(
        results, config.min_drift_rows, int(recent.sum())
    )
    return save(session, model_id, results)


def save(session, model_id, results):
    session.execute(
        insert(model_monitoring_results).values(
            id=uuid4(), model_id=model_id, results=results
        )
    )
    return results
