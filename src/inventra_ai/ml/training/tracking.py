"""Local MLflow tracking for reproducible training reports."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def track(config, run_id, family, source, report, metadata):
    from mlflow import MlflowClient

    root = config.tracking_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    remote = os.getenv("INVENTRA_TRACKING")
    if remote and remote != "http://mlflow:5000":
        raise ValueError("Unsupported internal tracking destination")
    client = MlflowClient(
        tracking_uri=remote or "sqlite:///" + (root / "tracking.db").as_posix()
    )
    name = f"inventra-{source.lower()}-{family}"
    experiment = client.get_experiment_by_name(name)
    experiment_id = (
        experiment.experiment_id
        if experiment
        else client.create_experiment(
            name, artifact_location=None if remote else (root / name).as_uri()
        )
    )
    run = client.create_run(
        experiment_id,
        tags={
            "inventra.training_run_id": str(run_id),
            "inventra.source": source,
            "inventra.dataset_version": report["dataset_version"],
            "inventra.framework": metadata.get("framework", "scikit-learn"),
        },
    )
    tracking_id = run.info.run_id
    try:
        values = {
            "seed": config.seed,
            "algorithm": report["selected"]["algorithm"],
            **report["selected"]["parameters"],
        }
        for key, value in values.items():
            client.log_param(tracking_id, key, value)
        for label, payload in (
            ("validation", report["selected"]["validation"]),
            ("test", report["test"]),
        ):
            for key, value in payload.items():
                if isinstance(value, (int, float)):
                    client.log_metric(tracking_id, label + "_" + key, value)
        client.log_metric(tracking_id, "training_seconds", report["seconds"])
        with TemporaryDirectory(dir=root) as folder:
            file = Path(folder) / "evaluation.json"
            file.write_text(
                json.dumps({"report": report, "model": metadata}), encoding="utf-8"
            )
            client.set_tag(
                tracking_id, "inventra.report_sha256",
                hashlib.sha256(file.read_bytes()).hexdigest(),
            )
            client.log_artifact(tracking_id, str(file))
    except Exception:
        client.set_terminated(tracking_id, status="FAILED")
        raise
    client.set_terminated(tracking_id)
    return {"experiment_id": experiment_id, "run_id": tracking_id}
