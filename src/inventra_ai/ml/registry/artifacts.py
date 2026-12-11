"""Publish immutable artifacts and load only registered, trusted local bytes."""

import hashlib
import io
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory

from inventra_ai.data_engineering.datasets.artifacts import checksum, safe_path
from inventra_ai.ml.datasets.load import Unavailable

MAX_ARTIFACT_BYTES = 256 * 1024 * 1024
PACKAGES = ("numpy", "pandas", "scipy", "scikit-learn", "joblib", "xgboost", "lightgbm")


def dependencies():
    versions = {}
    for package in PACKAGES:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            continue
    return versions


def publish(root, model_id, model, metadata):
    import joblib

    root.mkdir(parents=True, exist_ok=True)
    destination = safe_path(root, str(model_id))
    with TemporaryDirectory(prefix="staging-", dir=root) as temporary:
        stage = Path(temporary) / "version"
        stage.mkdir()
        artifact = stage / "pipeline.joblib"
        joblib.dump({"pipeline": model, "metadata": metadata}, artifact, compress=3)
        if artifact.stat().st_size > MAX_ARTIFACT_BYTES:
            raise Unavailable("Model artifact exceeds the configured size limit")
        digest = checksum(artifact)
        if destination.exists():
            raise Unavailable("Model version directory already exists")
        stage.rename(destination)
    return digest


def verified_bytes(root, registration):
    try:
        artifact = safe_path(root, str(registration["id"]), "pipeline.joblib")
        with artifact.open("rb") as stream:
            blob = stream.read(MAX_ARTIFACT_BYTES + 1)
        if (
            len(blob) > MAX_ARTIFACT_BYTES
            or hashlib.sha256(blob).hexdigest() != registration["artifact_checksum"]
        ):
            raise ValueError
        return blob
    except (OSError, ValueError):
        raise Unavailable("Registered model artifact integrity check failed") from None


def load(root, registration):
    import joblib

    blob = verified_bytes(root, registration)
    metadata = registration["contract"]
    current = dependencies()
    if any(
        current.get(key) != value for key, value in metadata["dependencies"].items()
    ):
        raise Unavailable("Registered model requires its original dependency versions")
    packed = joblib.load(io.BytesIO(blob))
    if packed["metadata"] != metadata:
        raise Unavailable("Registered model contract mismatch")
    return packed["pipeline"]
