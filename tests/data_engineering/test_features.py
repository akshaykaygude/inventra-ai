"""Deterministic sources, temporal correctness and artifact safety."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pandas as pd
import pyarrow.parquet as pq
import pytest

from inventra_ai.data_engineering.config import PipelineConfig
from inventra_ai.data_engineering.contracts.sources import SOURCES, source_table
from inventra_ai.data_engineering.datasets.artifacts import (
    safe_path,
    stage_bundle,
    verify_bundle,
)
from inventra_ai.data_engineering.features.build import BUILDERS
from inventra_ai.data_engineering.features.temporal import chronology, daily_windows
from inventra_ai.data_engineering.synthetic.generator import FIXTURE, generate
from inventra_ai.data_engineering.transformers.star import transform
from inventra_ai.data_engineering.validators.quality import (
    Quality,
    QualityFailure,
    clean,
    normalize,
    validate_source,
)


@pytest.fixture(scope="module")
def fictional():
    simulation = generate(FIXTURE)
    quality = Quality()
    frames = clean(simulation.records, quality)
    validate_source(frames, quality)
    return simulation, transform(
        frames,
        quality,
        simulation.captured_at,
        "Asia/Kolkata",
        100000,
        simulation,
    )


def test_reproducible_generation_and_provenance(fictional):
    sim, data = fictional
    assert sim.records == generate(FIXTURE).records
    assert sim.provenance["label"] == "SYNTHETIC"
    assert len(sim.customer_ids) == FIXTURE.customers
    assert "admins" not in SOURCES and "customers" not in SOURCES
    excluded = {
        "password_hash",
        "email",
        "phone",
        "tax_id",
        "notes",
        "idempotency_key",
        "customer_id",
    }
    assert not any(excluded.intersection(spec.columns) for spec in SOURCES.values())
    assert len(data.tables["fact_daily_demand"]) == FIXTURE.days * FIXTURE.products
    assert data.tables["fact_daily_demand"].demand_observed.all()
    assert data.tables["fact_daily_demand"].confirmed_demand_quantity.eq(0).any()
    assert not data.tables["fact_inventory_daily_snapshot"].empty


def test_cleaning_types_and_timezone():
    table = source_table("stock_movements")
    amount = normalize("123456789.123", table.c.quantity)
    assert amount == Decimal("123456789.123")
    for value in (None, 0.25, "NaN", "Infinity", "1.0012"):
        with pytest.raises(ValueError):
            normalize(value, table.c.quantity)
    assert normalize("2025-01-01T05:30:00+05:30", table.c.created_at) == datetime(
        2025, 1, 1, tzinfo=UTC
    )
    with pytest.raises(ValueError):
        normalize("2025-01-01T00:00:00", table.c.created_at)


@pytest.mark.parametrize(
    "tamper", ["duplicate", "bad_arithmetic", "missing_parent", "missing_column"]
)
def test_source_quality_blocks_publication(tamper):
    simulation = generate(FIXTURE)
    rows = simulation.records["stock_movements"]
    if tamper == "duplicate":
        rows.append(rows[0].copy())
    elif tamper == "bad_arithmetic":
        rows[0]["quantity_after"] += 1
    elif tamper == "missing_parent":
        rows[0]["transaction_id"] = uuid4()
    else:
        rows[0].pop("quantity_before")
    quality = Quality()
    with pytest.raises(QualityFailure):
        validate_source(clean(simulation.records, quality), quality)
    assert any(
        not row["passed"] and row["severity"] == "CRITICAL" for row in quality.checks
    )


def test_past_windows_and_temporal_purge():
    start = date(2025, 1, 1)
    frame = pd.DataFrame(
        {
            "date": [start + timedelta(days=i) for i in range(10)],
            "series": "a",
            "target": range(10),
        }
    )
    baseline = daily_windows(frame, ["series"], "target")
    changed = frame.copy()
    changed.loc[7:, "target"] = 999
    result = daily_windows(changed, ["series"], "target")
    assert result.loc[7, "rolling_mean_7"] == baseline.loc[7, "rolling_mean_7"] == 3
    assert result.loc[7, "demand_lag_1"] == 6
    frame["label_end"] = frame.date.map(lambda day: day + timedelta(days=3))
    split, boundaries = chronology(frame, "date", 0.6, 0.2, "label_end")
    assert split.loc[3, "split"] == "purged"
    assert split.loc[6, "split"] == "purged"
    assert split.loc[9, "split"] == "test"
    assert boundaries["validation_start"] == "2025-01-07"


def test_published_datasets_are_reproducible_and_censored(tmp_path, fictional):
    sim, data = fictional
    config = PipelineConfig(artifact_root=tmp_path)
    checksums = []
    for _ in range(2):
        with stage_bundle(
            data, config, uuid4(), "SYNTHETIC", {}, sim.provenance, sim.captured_at
        ) as staged:
            folder, _, manifests = staged
            assert len(verify_bundle(folder)) == 4
            expected = {
                manifest["dataset_name"]: manifest["checksum"] for manifest in manifests
            }
            checksums.append(expected)
            for manifest in manifests:
                assert set(manifest["feature_columns"]).isdisjoint(
                    manifest["target_columns"]
                )
                assert "target_end" not in manifest["feature_columns"]
                rows = pq.read_table(
                    folder / (manifest["dataset_name"] + ".parquet")
                ).to_pandas()
                assert rows.source_type.eq("SYNTHETIC").all()
                if "target_censored" in rows:
                    for target in manifest["target_columns"]:
                        assert rows.loc[rows.target_censored, target].isna().all()
                if manifest["dataset_name"] == "inventory_anomaly":
                    assert int(rows.anomaly_label.sum()) == len(sim.anomalies) > 0
            damaged = folder / "demand_forecasting.parquet"
            damaged.write_bytes(damaged.read_bytes() + b"unexpected")
            with pytest.raises(ValueError):
                verify_bundle(folder)
    assert checksums[0] == checksums[1]


def test_strict_prior_supplier_and_inventory_features(fictional):
    _, data = fictional
    supplier, *_ = BUILDERS["supplier_performance"](data, 100000)
    first = (
        supplier.sort_values("confirmed_on")
        .groupby(["supplier_id", "product_id"])
        .head(1)
    )
    assert first.historical_average_lead_time.isna().all()
    demand, *_ = BUILDERS["demand_forecasting"](data, 100000)
    first = demand.sort_values("date").groupby("product_id").head(1)
    assert first.historical_inventory_quantity.isna().all()
    expiry, *_ = BUILDERS["expiry_risk"](data, 100000)
    assert expiry.future_expiry_exposure.isna().any()
    assert expiry.future_expiry_exposure.eq(True).any()


@pytest.mark.parametrize(
    "bad", ["..", "../other", "C:/Windows", "sub/path", "sub\\path", "."]
)
def test_artifact_path_safety(tmp_path, bad):
    with pytest.raises(ValueError):
        safe_path(tmp_path, bad)
