"""Unified activation and prediction of a registered PyTorch checkpoint."""

from datetime import timedelta
from importlib.metadata import version
from uuid import uuid4

import pytest
from sqlalchemy import insert

from inventra_ai.data_engineering.config import PipelineConfig
from inventra_ai.data_engineering.pipelines.run import run
from inventra_ai.data_engineering.synthetic.generator import FIXTURE
from inventra_ai.db.session import create_session_factory
from inventra_ai.deep_learning.models.networks import Network, NetworkSpec
from inventra_ai.deep_learning.sequences.windows import windows
from inventra_ai.ml.config import MLConfig
from inventra_ai.ml.datasets.load import load_dataset
from inventra_ai.ml.registry.artifacts import publish
from inventra_ai.ml.registry.service import event
from inventra_ai.ml.registry.tables import model_versions, training_runs
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client

pytestmark = pytest.mark.postgresql


def test_shared_registry_and_prediction_history(
    client, postgres_engine, tmp_path, monkeypatch
):
    data_root, model_root = tmp_path / "data", tmp_path / "models"
    config = MLConfig(dataset_root=data_root, model_root=model_root)
    file = tmp_path / "ml.toml"
    file.write_text(
        f'dataset_root = "{data_root.as_posix()}"\n'
        f'model_root = "{model_root.as_posix()}"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("INVENTRA_ML_CONFIG", str(file))
    run(
        postgres_engine,
        PipelineConfig(artifact_root=data_root),
        "SYNTHETIC",
        profile=FIXTURE,
    )
    factory = create_session_factory(postgres_engine)
    with factory.begin() as session:
        data = load_dataset(session, config, "demand", "SYNTHETIC")
        row = data.frame.loc[list(windows(data.frame, 7))].iloc[-1]
        run_id, model_id = uuid4(), uuid4()
        network = Network(
            NetworkSpec(
                architecture="lstm",
                inputs=1,
                hidden=8,
                layers=1,
                dropout=0.1,
                length=7,
                kernel=3,
                latent=4,
            )
        )
        metadata = {
            "framework": "pytorch",
            "family": "demand",
            "network": network.spec.model_dump(mode="json"),
            "preprocessing": {"mean": 0.0, "scale": 1.0},
            "dependencies": {"torch": version("torch")},
            "numeric": list(data.contract.numeric),
            "categorical": list(data.contract.categorical),
            "schema_version": data.registration["schema_version"],
            "source_identity": data.registration["manifest"]["provenance"].get(
                "source_identity"
            ),
            "threshold": 0.5,
            "operational_eligible": False,
        }
        registered = dict(
            id=model_id,
            training_run_id=run_id,
            family="demand",
            source_type="SYNTHETIC",
            algorithm="lstm",
            contract=metadata,
            parameters={},
            artifact_checksum=publish(model_root, model_id, network, metadata),
        )
        session.execute(
            insert(training_runs).values(
                id=run_id,
                family="demand",
                source_type="SYNTHETIC",
                status="SUCCEEDED",
                configuration={"framework": "pytorch"},
                dataset_id=data.registration["id"],
                result={},
            )
        )
        session.execute(insert(model_versions).values(**registered))
        event(session, registered, "VALIDATED")
    root = "/api/v1"
    detail = client.get(f"{root}/deep-learning/models/{model_id}?source_type=SYNTHETIC")
    assert detail.status_code == 200
    assert "preprocessing" not in detail.json()["contract"]
    activation = f"{root}/ml/models/{model_id}/activate"
    assert (
        client.post(activation, params={"source_type": "OPERATIONAL"}).status_code
        == 409
    )
    assert (
        client.post(activation, params={"source_type": "SYNTHETIC"}).status_code == 200
    )
    subject = {
        "date": row.date.isoformat(),
        "product_id": row.product_id,
        "warehouse_id": row.warehouse_id,
        "unit_of_measure": row.unit_of_measure,
    }
    bad = subject | {"date": (row.date - timedelta(days=60)).isoformat()}
    response = client.post(
        f"{root}/ml/predict/batch",
        json={
            "source_type": "SYNTHETIC",
            "family": "demand",
            "subjects": [subject, bad],
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["summary"]["failures"] == 1
    record = result["items"][0]
    assert record["result"]["predicted_demand"] > 0
    assert (
        client.get(
            f"{root}/ml/predictions/{record['id']}?source_type=SYNTHETIC"
        ).status_code
        == 200
    )
    auth = client.headers.pop("Authorization")
    assert (
        client.get(f"{root}/deep-learning/summary?source_type=SYNTHETIC").status_code
        == 401
    )
    client.headers["Authorization"] = auth
