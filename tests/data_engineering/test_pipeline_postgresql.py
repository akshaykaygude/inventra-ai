"""Real PostgreSQL analytics loading, extraction, recovery, and monitoring."""

from datetime import timedelta
from importlib import import_module
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text

from inventra_ai.core.security import create_access_token
from inventra_ai.data_engineering.config import PipelineConfig
from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.data_engineering.datasets.artifacts import safe_path, verify_bundle
from inventra_ai.data_engineering.extractors.postgresql import operational_extract
from inventra_ai.data_engineering.pipelines.run import (
    LOCK,
    PipelineBusy,
    PipelineFailed,
    run,
)
from inventra_ai.data_engineering.synthetic.generator import FIXTURE
from inventra_ai.db.session import create_session_factory
from inventra_ai.models import Admin
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_inventory_postgresql import view
from tests.test_orders_postgresql import exercise_orders
from tests.test_supplier_postgresql import ROOT

pytestmark = pytest.mark.postgresql


def _count(connection, table, *filters):
    return connection.scalar(select(func.count()).select_from(table).where(*filters))


def test_synthetic_atomic_idempotent_load_and_monitoring(
    client, postgres_engine, tmp_path
):
    config = PipelineConfig(artifact_root=tmp_path, chunk_size=125)
    first = run(postgres_engine, config, "SYNTHETIC", profile=FIXTURE)
    second = run(
        postgres_engine, config, "SYNTHETIC", profile=FIXTURE, incremental=True
    )
    assert second["extracted_rows"] < first["extracted_rows"]
    assert first["analytical_counts"] == second["analytical_counts"]
    assert {row["version"] for row in first["dataset_versions"]} == {
        row["version"] for row in second["dataset_versions"]
    }
    assert (
        len(
            verify_bundle(
                safe_path(
                    tmp_path,
                    "features",
                    "synthetic",
                    first["dataset_versions"][0]["bundle"],
                )
            )
        )
        == 4
    )
    with postgres_engine.connect() as connection:
        assert _count(connection, a.dataset_versions) == 4
        assert (
            _count(connection, a.fact_stock_movements)
            == first["source_counts"]["stock_movements"]
        )
        assert connection.scalar(text("select count(*) from products")) == 0
        assert connection.scalar(text("select count(*) from customers")) == 0
    base = "/data-engineering"
    meta = view(client, base + "/datasets", source_type="SYNTHETIC", page_size=2)
    assert meta["total"] == 4 and meta["total_pages"] == 2
    assert view(client, base + "/datasets/" + meta["items"][0]["id"])["row_count"] > 0
    run_meta = view(client, base + "/runs/" + first["run_id"])
    assert run_meta["status"] == "SUCCESS" and run_meta["duration_seconds"] > 0
    quality = view(
        client, base + "/runs/" + first["run_id"] + "/quality", severity="CRITICAL"
    )
    assert quality["total"] > 0 and all(row["passed"] for row in quality["items"])
    assert view(client, base + "/summary")["dataset_count"] == 4
    assert len(view(client, base + "/pipelines")["pipelines"]) == 2
    assert str(tmp_path) not in str(meta)
    auth = client.headers.pop("Authorization")
    assert client.get(ROOT + base + "/runs").status_code == 401
    with create_session_factory(postgres_engine)() as session:
        inactive = session.scalar(select(Admin.id).where(~Admin.is_active))
    client.headers["Authorization"] = "Bearer " + create_access_token(
        inactive, client.app.state.settings
    )
    assert client.get(ROOT + base + "/summary").status_code == 403
    client.headers["Authorization"] = auth


def test_operational_overlap_failed_run_and_recovery(
    client, postgres_engine, tmp_path, monkeypatch
):
    exercise_orders(client)
    config = PipelineConfig(artifact_root=tmp_path, chunk_size=2)
    first = run(postgres_engine, config, "OPERATIONAL", source_engine=postgres_engine)
    assert first["source_counts"]["goods_receipt_items"] == 2
    assert first["source_counts"]["sales_dispatch_items"] == 2
    assert first["analytical_counts"]["fact_stock_movements"] == 4
    with postgres_engine.connect() as connection:
        cursors = {
            row.source_table: (row.cursor_at, row.cursor_id)
            for row in connection.execute(select(a.pipeline_watermarks))
        }
        count = _count(connection, a.dim_category)
    late = uuid4()
    with postgres_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO categories (id,name,created_at,updated_at) "
                "VALUES (:key,'Late fictional category',:stamp,:stamp)"
            ),
            {"key": late, "stamp": cursors["categories"][0] - timedelta(minutes=1)},
        )
    overlap = operational_extract(postgres_engine, config, cursors, True)
    assert late in {record["id"] for record in overlap.records["categories"]}
    assert overlap.cursors["categories"] == cursors["categories"]
    module = import_module("inventra_ai.data_engineering.pipelines.run")

    def break_artifacts(*_args):
        raise ValueError("Transient test failure that must remain private")

    with monkeypatch.context() as patch:
        patch.setattr(module, "stage_bundle", break_artifacts)
        with pytest.raises(PipelineFailed, match="PIPELINE_STAGE_FAILED"):
            run(
                postgres_engine,
                config,
                "OPERATIONAL",
                source_engine=postgres_engine,
                incremental=True,
            )
    with postgres_engine.connect() as connection:
        assert _count(connection, a.dim_category) == count
        assert (
            _count(connection, a.pipeline_runs, a.pipeline_runs.c.status == "FAILED")
            == 1
        )
        assert {
            row.source_table: (row.cursor_at, row.cursor_id)
            for row in connection.execute(select(a.pipeline_watermarks))
        } == cursors
    recovered = run(
        postgres_engine,
        config,
        "OPERATIONAL",
        source_engine=postgres_engine,
        incremental=True,
    )
    assert recovered["analytical_counts"]["dim_category"] == count + 1
    with postgres_engine.connect() as connection:
        assert _count(connection, a.fact_stock_movements) == 4
        assert (
            connection.scalar(
                text("select sum(quantity_on_hand) from inventory_balances")
            )
            == 70
        )

    def reject_other_source_history(*_args):
        pytest.fail("A new operational source must not reuse the old capture history")

    with monkeypatch.context() as patch:
        patch.setattr(module, "_fingerprint", lambda *_args: "different-source")
        patch.setattr(module.loader, "captured_history", reject_other_source_history)
        with pytest.raises(PipelineFailed, match="SOURCE_IDENTITY_CHANGED"):
            run(
                postgres_engine,
                config,
                "OPERATIONAL",
                source_engine=postgres_engine,
                incremental=True,
            )
        switched = run(
            postgres_engine, config, "OPERATIONAL", source_engine=postgres_engine
        )
    assert switched["analytical_counts"] == recovered["analytical_counts"]
    assert {row["checksum"] for row in switched["dataset_versions"]} == {
        row["checksum"] for row in recovered["dataset_versions"]
    }
    assert {row["version"] for row in switched["dataset_versions"]}.isdisjoint(
        row["version"] for row in recovered["dataset_versions"]
    )


def test_concurrent_pipeline_lock(postgres_engine, batch_schema, tmp_path):
    config = PipelineConfig(artifact_root=tmp_path)
    with postgres_engine.connect() as connection:
        connection.execute(text("select pg_advisory_lock(:key)"), {"key": LOCK})
        connection.commit()
        try:
            with pytest.raises(PipelineBusy):
                run(postgres_engine, config, "SYNTHETIC", profile=FIXTURE)
        finally:
            connection.execute(text("select pg_advisory_unlock(:key)"), {"key": LOCK})
            connection.commit()
