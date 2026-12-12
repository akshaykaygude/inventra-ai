"""Load source-scoped versions and check the DEV-018 artifact contract."""

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select

from inventra_ai.data_engineering.config import SCHEMA_VERSION
from inventra_ai.data_engineering.contracts.analytics import dataset_versions
from inventra_ai.data_engineering.datasets.artifacts import safe_path, verify_bundle
from inventra_ai.ml.contracts.datasets import CONTRACTS, DatasetContract


class Unavailable(ValueError):
    """A safe, user-facing reason that a required ML input is unavailable."""


@dataclass(frozen=True)
class Dataset:
    registration: dict
    contract: DatasetContract
    frame: pd.DataFrame


def check_compatibility(data, metadata):
    if (
        metadata.get("schema_version") != data.registration["schema_version"]
        or metadata.get("numeric") != list(data.contract.numeric)
        or metadata.get("categorical") != list(data.contract.categorical)
        or metadata.get("source_identity")
        != data.registration["manifest"]["provenance"].get("source_identity")
    ):
        raise Unavailable("Published features are incompatible with this model")


def load_dataset(session, config, family, source, version=None):
    contract = CONTRACTS[family]
    columns = dataset_versions.c
    query = select(dataset_versions).where(
        columns.source_type == source, columns.dataset_name == contract.name
    )
    if version is not None:
        query = query.where(columns.version == version)
    row = (
        session.execute(query.order_by(columns.created_at.desc(), columns.id).limit(1))
        .mappings()
        .first()
    )
    if row is None:
        raise Unavailable("Dataset version is unavailable for this source")
    if row["row_count"] > config.max_dataset_rows:
        raise Unavailable("Dataset exceeds the configured row limit")
    manifest = row["manifest"]
    try:
        folder = safe_path(
            config.dataset_root, "features", source.lower(), manifest["bundle"]
        )
        verified = next(
            item
            for item in verify_bundle(folder)
            if item["dataset_name"] == contract.name
        )
        keys = ("version", "checksum", "row_count", "schema_version", "source_type")
        if verified != manifest or any(verified[key] != row[key] for key in keys):
            raise ValueError("Registry mismatch")
        if (
            row["schema_version"] != SCHEMA_VERSION
            or manifest["quality_status"] != "PASSED"
        ):
            raise ValueError("Unsupported schema or quality status")
        artifact = pq.read_table(safe_path(folder, contract.name + ".parquet"))
        if {field.name: str(field.type) for field in artifact.schema} != manifest[
            "columns"
        ]:
            raise ValueError("Artifact schema mismatch")
        frame = artifact.to_pandas()
        validate_contract(frame, manifest, contract, source)
    except (OSError, KeyError, TypeError, ValueError, StopIteration, pa.ArrowException):
        raise Unavailable(
            "Dataset integrity or feature contract verification failed"
        ) from None
    return Dataset(dict(row), contract, frame)


def validate_contract(frame, manifest, contract, source):
    features = {*contract.numeric, *contract.categorical}
    required = features | {
        contract.target,
        contract.day,
        "split",
        "source_type",
        *contract.subject,
    }
    if contract.target_end:
        required.update((contract.target_end, "target_censored"))
    if not required <= set(frame):
        raise ValueError("Required columns are missing")
    if not features <= set(manifest["feature_columns"]):
        raise ValueError("Features are outside the manifest allowlist")
    if contract.target not in manifest["target_columns"]:
        raise ValueError("Missing registered target")
    if not frame.source_type.eq(source).all():
        raise ValueError("Mixed dataset sources")
    if frame[contract.day].isna().any():
        raise ValueError("Missing observation dates")
    if frame.split.value_counts().to_dict() != manifest["split_counts"]:
        raise ValueError("Split row counts differ")
    days = frame[contract.day]
    coverage = [days.min().isoformat(), days.max().isoformat()] if len(days) else None
    if coverage != manifest["date_range"]:
        raise ValueError("Date coverage differs")
    bounds = manifest["split_boundaries"]
    expected = pd.Series("train", index=frame.index)
    if bounds["test_start"] is not None:
        validation, test = (
            date.fromisoformat(bounds[name])
            for name in ("validation_start", "test_start")
        )
        if validation >= test:
            raise ValueError("Invalid chronological boundaries")
        expected.loc[days >= validation] = "validation"
        expected.loc[days >= test] = "test"
        if contract.target_end:
            ends = pd.to_datetime(frame[contract.target_end])
            for partition, boundary in (("train", validation), ("validation", test)):
                expected.loc[
                    expected.eq(partition) & ends.ge(pd.Timestamp(boundary))
                ] = "purged"
    if not expected.eq(frame.split).all():
        raise ValueError("Invalid temporal membership or target overlap")


def features(frame, contract):
    result = frame.loc[:, [*contract.numeric, *contract.categorical]].copy()
    for field in contract.numeric:
        result[field] = pd.to_numeric(result[field], errors="raise").astype(float)
    return result.replace([np.inf, -np.inf], np.nan)


def eligible(frame, contract, *, supervised):
    mask = frame[list(contract.required_history)].notna().all(axis=1)
    if supervised:
        mask &= frame[contract.target].notna()
        if contract.target_end:
            mask &= frame.target_censored.eq(False) & frame[contract.target_end].notna()
    return frame.loc[mask]
