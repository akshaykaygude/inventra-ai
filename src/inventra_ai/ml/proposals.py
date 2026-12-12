"""Read-only human review aids. Never change registry state."""

import math
from datetime import UTC, datetime

from inventra_ai.ml.registry.artifacts import verified_bytes


def assess(root, registration, manifest, evidence, policy):
    """Evidence must come from the independent holdout review."""
    verified_bytes(root, registration)
    contract = registration["contract"]
    metric = policy["metrics"][registration["family"]]
    score = evidence["test"][metric]
    baseline = evidence["baseline"][metric]
    age = (datetime.now(UTC) - evidence["evaluated_at"]).total_seconds()
    source = registration["source_type"]
    checks = {
        "scope": source == manifest["source_type"] == evidence["source"],
        "criteria": source == "SYNTHETIC"
        or (
            source == "OPERATIONAL"
            and bool(policy.get("operational_review"))
            and evidence.get("eligible_operational_data") is True
        ),
        "dataset": manifest["quality_status"] == "PASSED"
        and manifest["version"] == contract["dataset_version"],
        "schema": manifest["feature_columns"] == evidence["features"]
        and manifest["schema_version"] == evidence["schema_version"],
        "dependencies": bool(contract["dependencies"])
        and contract["dependencies"] == evidence["dependencies"],
        "chronology": evidence["leakage_review_passed"] is True,
        "fresh": 0 <= age <= policy["max_days"] * 86400,
        "sample": evidence["verified_labels"] >= policy["minimum"] > 0,
        "baseline": all(
            type(v) in (float, int) and math.isfinite(v) for v in (score, baseline)
        )
        and (score < baseline if metric == "mae" else score > baseline),
    }
    return [key for key, ok in checks.items() if not ok]


def retraining(results, minimum, new_observations, degraded=False):
    summary = results["summary"]
    drift = results["drift"]
    performance = results["performance"]
    if (
        summary.get("artifact_integrity") != "verified"
        or summary.get("publication_stale", True)
        or new_observations < minimum
        or minimum <= 0
    ):
        return []
    reasons = []
    if any(
        signal.get("drift") is True
        for signal in [drift.get("prediction", {})]
        + list(drift.get("numeric", {}).values())
        + list(drift.get("categorical", {}).values())
    ):
        reasons.append("distribution_shift")
    if degraded and performance["verified_outcomes"] >= minimum:
        reasons.append("verified_degradation")
    return reasons
