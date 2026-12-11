"""Compare on matched cohorts and persist through the shared ML registry."""

from importlib.metadata import version
from time import monotonic
from uuid import uuid4

import numpy as np
from sklearn.metrics import f1_score
from sqlalchemy import func, insert, update
from torch.utils.tensorboard import SummaryWriter

from inventra_ai.deep_learning.evaluation.cohorts import cohorts
from inventra_ai.deep_learning.explainability.contributions import explain
from inventra_ai.deep_learning.inference.checkpoint import NeuralPipeline
from inventra_ai.deep_learning.training.engine import fit
from inventra_ai.deep_learning.tuning.search import tune
from inventra_ai.ml.baselines.models import ALGORITHMS as BASELINES
from inventra_ai.ml.datasets.load import Unavailable, load_dataset
from inventra_ai.ml.registry.artifacts import artifact_name, publish
from inventra_ai.ml.registry.service import event
from inventra_ai.ml.registry.tables import (
    model_evaluations,
    model_versions,
    training_runs,
)
from inventra_ai.ml.training.run import fit as fit_classical
from inventra_ai.ml.training.run import metrics, objective, scores, threshold_for
from inventra_ai.ml.training.tracking import track

CLASSICAL = {
    "demand": "lightgbm",
    "expiry-risk": "random-forest",
    "supplier-delay": "random-forest",
    "anomaly": "isolation-forest",
}


def threshold(family, contract, validation, predicted, reference, config):
    if family == "anomaly":
        return float(np.quantile(reference, 1 - config.contamination))
    if family == "expiry-risk":
        actual = validation[contract.target].astype(int)
        return max(
            [float(value) for value in np.linspace(0.1, 0.9, 17)],
            key=lambda value: f1_score(actual, predicted >= value, zero_division=0),
        )
    return config.classification_threshold


def compare(dataset, family, architectures, config, ml, run_id):
    started = monotonic()
    deadline = started + config.timeout_seconds
    (train, validation, test), history = cohorts(dataset, family, config)
    contract = dataset.contract
    source = dataset.registration["source_type"]
    comparison, fits = [], {}

    def quality(rows, values, cutoff=0.5):
        return metrics(family, contract, rows, values, cutoff, source)

    for name in (*BASELINES[family], CLASSICAL[family]):
        if monotonic() >= deadline:
            break
        try:
            began = monotonic()
            classical = fit_classical(name, family, contract, ml, train, {})
            trained = monotonic()
            predicted = scores(classical, contract, family, validation)
            cutoff = threshold_for(
                family, classical, contract, ml, train, validation, predicted
            )
            result = quality(validation, predicted, cutoff)
            comparison.append(
                {
                    "algorithm": name,
                    "framework": "classical",
                    "validation": result,
                    "objective": objective(family, result),
                    "threshold": cutoff,
                    "seconds": trained - began,
                    "inference_seconds": monotonic() - trained,
                }
            )
            fits[name] = classical
        except (ImportError, ValueError) as error:
            comparison.append({"algorithm": name, "status": type(error).__name__})

    for name in architectures:

        def fit_trial(settings, prior, future, writer=None):
            return fit(
                dataset,
                family,
                name,
                prior,
                future,
                history,
                settings,
                deadline,
                lambda predicted: objective(family, quality(future, predicted)),
                writer,
            )

        began = monotonic()
        try:
            settings, trials = tune(config, name, dataset, train, deadline, fit_trial)
            with SummaryWriter(
                str(config.tensorboard_root / str(run_id) / name)
            ) as writer:
                model, preprocessing, details = fit_trial(
                    settings, train, validation, writer
                )
            pipeline = NeuralPipeline(model, preprocessing)
            trained = monotonic()
            predicted = pipeline.predict(contract, validation, history=history)
            normal = train
            if family == "anomaly" and source == "SYNTHETIC":
                normal = train.loc[train[contract.target].eq(False)]
            reference = (
                pipeline.predict(contract, normal, history=history)
                if family == "anomaly"
                else []
            )
            cutoff = threshold(family, contract, validation, predicted, reference, ml)
            result = quality(validation, predicted, cutoff)
            comparison.append(
                {
                    **details,
                    "algorithm": name,
                    "framework": "pytorch",
                    "validation": result,
                    "objective": objective(family, result),
                    "threshold": cutoff,
                    "seconds": trained - began,
                    "inference_seconds": monotonic() - trained,
                    "trials": trials,
                    "parameters_used": settings.model_dump(
                        mode="json", exclude={"tensorboard_root"}
                    ),
                }
            )
            fits[name] = pipeline
        except Unavailable as error:
            comparison.append(
                {"algorithm": name, "status": "unavailable", "reason": str(error)}
            )

    def winner(framework):
        eligible = [
            item
            for item in comparison
            if item.get("framework") == framework and item["objective"] is not None
        ]
        return min(eligible, key=lambda item: item["objective"]) if eligible else None

    neural = winner("pytorch")
    classical = winner("classical")
    if neural is None and family == "anomaly" and source == "OPERATIONAL":
        neural = next(
            (entry for entry in comparison if entry.get("framework") == "pytorch"),
            None,
        )
    if neural is None:
        raise Unavailable(
            "No neural architecture has a defined validation selection metric"
        )
    preferred = min(
        [item for item in (classical, neural) if item is not None],
        key=lambda item: (
            item["objective"] if item["objective"] is not None else float("inf")
        ),
    )
    chosen = fits[neural["algorithm"]]
    after_selection = chosen.predict(contract, test, history=history)
    final = quality(test, after_selection, neural["threshold"])
    classical_test = None
    if classical:
        other = scores(fits[classical["algorithm"]], contract, family, test)
        classical_test = quality(test, other, classical["threshold"])
    sample = train.sample(min(len(train), 16), random_state=config.seed)
    explanation = explain(
        chosen, contract, chosen.prepare(contract, sample, history=history)
    )
    report = {
        "selected": neural | {"parameters": neural["parameters_used"]},
        "preferred": preferred["algorithm"],
        "classical_selected": classical,
        "test": final,
        "classical_test": classical_test,
        "comparison": comparison,
        "importance": explanation,
        "source_type": source,
        "dataset_version": dataset.registration["version"],
        "cohorts": dict(
            zip(
                ("train", "validation", "test"),
                map(len, (train, validation, test)),
                strict=True,
            )
        ),
        "sequence_count": len(history),
        "mode": (
            "frozen_after_declared_cutoff"
            if config.previously_observed_through
            else "exploratory"
        ),
        "seconds": monotonic() - started,
        "tensorboard_run": f"{run_id}/{neural['algorithm']}",
    }
    return chosen, report


def execute(factory, ml, config, family, architectures, source, dataset_version=None):
    run_id, model_id = uuid4(), uuid4()
    with factory.begin() as session:
        dataset = load_dataset(session, ml, family, source, dataset_version)
        session.execute(
            insert(training_runs).values(
                id=run_id,
                family=family,
                source_type=source,
                dataset_id=dataset.registration["id"],
                status="RUNNING",
                configuration={
                    "framework": "pytorch",
                    **config.model_dump(mode="json", exclude={"tensorboard_root"}),
                },
                result={},
            )
        )
    try:
        selected, report = compare(dataset, family, architectures, config, ml, run_id)
        registration = dataset.registration
        spec = selected.model.spec
        metadata = {
            "framework": "pytorch",
            "architecture": spec.architecture,
            "network": spec.model_dump(mode="json"),
            "preprocessing": selected.preprocessing,
            "family": family,
            "source": source,
            "model_id": str(model_id),
            "dataset_version": registration["version"],
            "dataset_checksum": registration["checksum"],
            "source_identity": registration["manifest"]["provenance"].get(
                "source_identity"
            ),
            "schema_version": registration["schema_version"],
            "numeric": list(dataset.contract.numeric),
            "categorical": list(dataset.contract.categorical),
            "dependencies": {
                package: version(package) for package in ("torch", "numpy", "pandas")
            },
            "threshold": report["selected"]["threshold"],
            "operational_eligible": False,
        }
        digest = publish(ml.model_root, model_id, selected.model, metadata)
        report.update(
            model_id=str(model_id),
            artifact_checksum=digest,
            artifact_bytes=(ml.model_root / str(model_id) / artifact_name(metadata))
            .stat()
            .st_size,
        )
        report["tracking"] = track(
            ml.model_copy(update={"seed": config.seed}),
            run_id,
            family,
            source,
            report,
            metadata,
        )
        record = dict(
            id=model_id,
            training_run_id=run_id,
            family=family,
            source_type=source,
            algorithm=spec.architecture,
            artifact_checksum=digest,
            contract=metadata,
            parameters=report["selected"]["parameters"],
        )
        with factory.begin() as session:
            session.execute(insert(model_versions).values(**record))
            session.execute(
                insert(model_evaluations),
                [
                    {
                        "id": uuid4(),
                        "model_id": model_id,
                        "partition": key,
                        "results": result,
                    }
                    for key, result in (
                        ("validation", report["selected"]["validation"]),
                        ("test", report["test"]),
                    )
                ],
            )
            event(session, record, "CANDIDATE")
            if source == "SYNTHETIC" and objective(family, report["test"]) is not None:
                event(session, record, "VALIDATED")
            finish(session, run_id, "SUCCEEDED", report)
        return report | {"run_id": str(run_id), "status": "SUCCEEDED"}
    except Unavailable as error:
        status, report = "NOT_TRAINABLE", {"reason": str(error)}
    except Exception as error:
        status, report = "FAILED", {"reason": type(error).__name__}
    with factory.begin() as session:
        finish(session, run_id, status, report)
    return report | {"run_id": str(run_id), "status": status}


def finish(session, run_id, status, report):
    session.execute(
        update(training_runs)
        .where(training_runs.c.id == run_id)
        .values(status=status, result=report, updated_at=func.now())
    )
