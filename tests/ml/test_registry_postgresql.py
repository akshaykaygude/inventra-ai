"""Registry and approved-feature inference using disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.security import create_access_token
from inventra_ai.data_engineering.config import PipelineConfig
from inventra_ai.data_engineering.pipelines.run import run
from inventra_ai.data_engineering.synthetic.generator import FIXTURE
from inventra_ai.db.session import create_session_factory
from inventra_ai.ml.baselines.models import Baseline
from inventra_ai.ml.config import MLConfig
from inventra_ai.ml.datasets.load import Unavailable, eligible, load_dataset
from inventra_ai.ml.registry.artifacts import dependencies, load, publish
from inventra_ai.ml.registry.service import event, transition
from inventra_ai.ml.registry.tables import (
    model_deployments,
    model_versions,
    predictions,
    training_runs,
)
from inventra_ai.models import Admin
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client

pytestmark = pytest.mark.postgresql
ROOT = "/api/v1/ml"


def test_registry_activation_inference_immutability_and_isolation(
    client, postgres_engine, tmp_path, monkeypatch
):
    data_root = tmp_path / "datasets"
    model_root = tmp_path / "models"
    config_path = tmp_path / "ml.toml"
    config_path.write_text(
        f'dataset_root = "{data_root.as_posix()}"\n'
        f'model_root = "{model_root.as_posix()}"\nmax_batch_rows = 2\n'
    )
    monkeypatch.setenv("INVENTRA_ML_CONFIG", str(config_path))
    config = MLConfig(dataset_root=data_root, model_root=model_root)
    run(
        postgres_engine,
        PipelineConfig(artifact_root=data_root),
        "SYNTHETIC",
        profile=FIXTURE,
    )
    factory = create_session_factory(postgres_engine)
    headers = client.headers.pop("Authorization")
    assert client.get(ROOT + "/models?source_type=SYNTHETIC").status_code == 401
    with factory.begin() as session:
        inactive = session.scalar(select(Admin.id).where(~Admin.is_active))
        admin = session.scalar(select(Admin.id).where(Admin.is_active))
        dataset = load_dataset(session, config, "demand", "SYNTHETIC")
        with pytest.raises(Unavailable, match="unavailable"):
            load_dataset(session, config, "demand", "OPERATIONAL")
        prior = eligible(dataset.frame, dataset.contract, supervised=True)
        row = prior.iloc[-1]
        run_id = uuid4()
        session.execute(
            insert(training_runs).values(
                id=run_id,
                family="demand",
                source_type="SYNTHETIC",
                dataset_id=dataset.registration["id"],
                status="SUCCEEDED",
                configuration={},
                result={},
            )
        )
        registered = []
        for _ in range(2):
            model_id = uuid4()
            contract = {
                "dependencies": dependencies(),
                "numeric": list(dataset.contract.numeric),
                "categorical": list(dataset.contract.categorical),
                "source_identity": dataset.registration["manifest"]["provenance"].get(
                    "source_identity"
                ),
                "schema_version": dataset.registration["schema_version"],
                "threshold": 0.5,
                "operational_eligible": False,
            }
            digest = publish(model_root, model_id, Baseline("last-demand"), contract)
            model = dict(
                id=model_id,
                training_run_id=run_id,
                family="demand",
                source_type="SYNTHETIC",
                algorithm="last-demand",
                artifact_checksum=digest,
                contract=contract,
                parameters={},
            )
            session.execute(insert(model_versions).values(**model))
            event(session, model, "VALIDATED")
            registered.append(model)
    token = create_access_token(inactive, client.app.state.settings)
    client.headers["Authorization"] = "Bearer " + token
    assert client.get(ROOT + "/models?source_type=SYNTHETIC").status_code == 403
    client.headers["Authorization"] = headers
    model = registered[0]
    url = f"{ROOT}/models/{model['id']}/activate"
    assert client.post(url, params={"source_type": "OPERATIONAL"}).status_code == 409
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.execute(
            insert(model_versions).values(
                **(model | {"id": uuid4(), "source_type": "OPERATIONAL"})
            )
        )
    subject = {
        "date": row.date.isoformat(),
        "product_id": row.product_id,
        "warehouse_id": row.warehouse_id,
        "unit_of_measure": row.unit_of_measure,
    }
    payload = {"source_type": "SYNTHETIC", "subject": subject}
    assert (
        client.post(
            ROOT + "/predict/demand",
            json=payload | {"model_path": "../untrusted.joblib"},
        ).status_code
        == 422
    )
    assert client.post(ROOT + "/predict/demand", json=payload).status_code == 409

    def activate(record):
        with factory.begin() as session:
            transition(session, config, "SYNTHETIC", record["id"], "ACTIVE", admin)

    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(activate, registered))
    with factory() as session:
        deployment = model_deployments.c
        assert (
            len(
                session.scalars(
                    select(deployment.id).where(
                        deployment.status == "ACTIVE", deployment.ended_at.is_(None)
                    )
                ).all()
            )
            == 1
        )
    # Replace then roll back explicitly through the authenticated lifecycle API.
    for record in (registered[0], registered[1], registered[0]):
        restored = client.post(
            f"{ROOT}/models/{record['id']}/activate",
            params={"source_type": "SYNTHETIC"},
        )
        assert restored.status_code == 200
    response = client.post(ROOT + "/predict/demand", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["result"]["predicted_demand"] == row.demand_lag_1
    prediction = response.json()["items"][0]["id"]
    assert (
        client.get(
            f"{ROOT}/predictions/{prediction}?source_type=OPERATIONAL"
        ).status_code
        == 404
    )
    unsupported = client.post(
        ROOT + "/predict/demand", json=payload | {"subject": subject | {"horizon": 7}}
    ).json()
    assert unsupported["summary"]["failures"] == 1
    limited = client.post(
        ROOT + "/predict/batch",
        json={
            "source_type": "SYNTHETIC",
            "family": "demand",
            "subjects": [subject] * 3,
        },
    )
    assert limited.status_code == 409
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.execute(update(predictions).values(result={}))
    (model_root / str(model["id"]) / "pipeline.joblib").write_bytes(
        token_urlsafe(24).encode()
    )
    with pytest.raises(Unavailable, match="integrity"):
        load(model_root, model)
    assert client.post(url, params={"source_type": "SYNTHETIC"}).status_code == 409
