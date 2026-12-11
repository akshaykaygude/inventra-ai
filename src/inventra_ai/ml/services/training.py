"""CLI training orchestration with durable, source-scoped run records."""

from uuid import uuid4

from sqlalchemy import func, insert, update

from inventra_ai.ml.datasets.load import Unavailable, load_dataset
from inventra_ai.ml.explainability.importance import importance
from inventra_ai.ml.registry.artifacts import dependencies, publish
from inventra_ai.ml.registry.service import event
from inventra_ai.ml.registry.tables import (
    model_evaluations,
    model_versions,
    training_runs,
)
from inventra_ai.ml.training.run import objective, train_models
from inventra_ai.ml.training.tracking import track


def operational_acceptance(config, family, report):
    limits = {
        "demand": config.operational_max_demand_wape,
        "supplier-delay": config.operational_max_supplier_mae,
        "expiry-risk": (
            -config.operational_min_expiry_pr_auc
            if config.operational_min_expiry_pr_auc is not None
            else None
        ),
    }
    limit = limits.get(family)
    metric = objective(family, report["test"])
    return (
        limit is not None
        and metric is not None
        and metric <= limit
        and report["test"]["count"] >= config.min_train_rows
    )


def execute(factory, config, family, source, version=None, *, baselines_only=False):
    run_id, model_id = uuid4(), uuid4()
    with factory.begin() as session:
        dataset = load_dataset(session, config, family, source, version)
        session.execute(
            insert(training_runs).values(
                id=run_id,
                family=family,
                source_type=source,
                dataset_id=dataset.registration["id"],
                status="RUNNING",
                configuration=config.model_dump(mode="json"),
                result={},
            )
        )

    def finish(session, status, report):
        session.execute(
            update(training_runs)
            .where(training_runs.c.id == run_id)
            .values(status=status, result=report, updated_at=func.now())
        )

    try:
        fitted, report, train = train_models(
            dataset, family, config, baselines_only=baselines_only
        )
        metadata = {
            "model_id": str(model_id),
            "family": family,
            "source": source,
            "dataset_version": dataset.registration["version"],
            "dataset_checksum": dataset.registration["checksum"],
            "source_identity": dataset.registration["manifest"]["provenance"].get(
                "source_identity"
            ),
            "schema_version": dataset.registration["schema_version"],
            "numeric": list(dataset.contract.numeric),
            "categorical": list(dataset.contract.categorical),
            "dependencies": dependencies(),
            "threshold": report["selected"]["threshold"],
            "configuration": config.model_dump(
                mode="json", exclude={"model_root", "dataset_root", "tracking_root"}
            ),
            "operational_eligible": source == "OPERATIONAL"
            and operational_acceptance(config, family, report),
        }
        name = report["selected"]["algorithm"]
        report["importance"] = importance(
            fitted, dataset.contract, train, config.seed, name
        )
        if baselines_only:
            with factory.begin() as session:
                finish(session, "SUCCEEDED", report)
            return {"run_id": str(run_id), **report}
        digest = publish(config.model_root, model_id, fitted, metadata)
        report["tracking"] = track(config, run_id, family, source, report, metadata)
        model = dict(
            id=model_id,
            training_run_id=run_id,
            family=family,
            source_type=source,
            algorithm=name,
            artifact_checksum=digest,
            contract=metadata,
            parameters=report["selected"]["parameters"],
        )
        report.update(model_id=str(model_id), artifact_checksum=digest)
        with factory.begin() as session:
            session.execute(insert(model_versions).values(**model))
            session.execute(
                insert(model_evaluations),
                [
                    {
                        "id": uuid4(),
                        "model_id": model_id,
                        "partition": name,
                        "results": result,
                    }
                    for name, result in (
                        ("validation", report["selected"]["validation"]),
                        ("test", report["test"]),
                    )
                ],
            )
            event(session, model, "CANDIDATE")
            event(
                session,
                model,
                "VALIDATED" if report["eligible_for_activation"] else "REJECTED",
            )
            finish(session, "SUCCEEDED", report)
        return {"run_id": str(run_id), **report}
    except Unavailable as error:
        report = {"status": "NOT_TRAINABLE", "reason": str(error)}
    except Exception as error:
        report = {"status": "FAILED", "reason": type(error).__name__}
    with factory.begin() as session:
        finish(session, report["status"], report)
    return {"run_id": str(run_id), **report}
