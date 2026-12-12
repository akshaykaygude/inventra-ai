import hashlib
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from inventra_ai.ml.datasets.load import Unavailable
from inventra_ai.ml.proposals import assess, retraining


def test_review(tmp_path):
    policy = tomllib.loads(Path("configs/mlops/demo.toml").read_text())
    folder = tmp_path / "one"
    folder.mkdir()
    artifact = folder / "pipeline.joblib"
    artifact.write_bytes(b"opaque")
    reg = dict(
        id="one",
        family="demand",
        source_type="SYNTHETIC",
        artifact_checksum=hashlib.sha256(b"opaque").hexdigest(),
        contract=dict(dataset_version="a", dependencies={"numpy": "demo"}),
    )
    manifest = dict(
        source_type="SYNTHETIC",
        version="a",
        quality_status="PASSED",
        feature_columns=["n"],
        schema_version=1,
    )
    review = dict(
        test={"mae": 1},
        baseline={"mae": 2},
        evaluated_at=datetime.now(UTC),
        source="SYNTHETIC",
        features=["n"],
        schema_version=1,
        dependencies={"numpy": "demo"},
        leakage_review_passed=True,
        verified_labels=31,
    )
    assert not assess(tmp_path, reg, manifest, review, policy)
    review.update(
        source="OPERATIONAL",
        verified_labels=2,
        dependencies={},
        features=[],
        leakage_review_passed=False,
        test={"mae": 3},
    )
    assert set(assess(tmp_path, reg, manifest, review, policy)) == {
        "scope",
        "sample",
        "dependencies",
        "schema",
        "chronology",
        "baseline",
    }
    artifact.write_bytes(b"changed")
    with pytest.raises(Unavailable):
        assess(tmp_path, reg, manifest, review, policy)


def test_drift_requires_new_data():
    results = dict(
        summary=dict(artifact_integrity="verified", publication_stale=False),
        performance=dict(verified_outcomes=0),
        drift=dict(prediction=dict(drift=True)),
    )
    assert not retraining(results, 30, 2)
    assert retraining(results, 30, 40, True) == ["distribution_shift"]
