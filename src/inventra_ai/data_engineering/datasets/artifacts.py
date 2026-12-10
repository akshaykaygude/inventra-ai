"""Write complete, content-addressed Parquet bundles and portable manifests."""

import hashlib
import json
import re
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from inventra_ai.data_engineering.config import SCHEMA_VERSION
from inventra_ai.data_engineering.features.build import BUILDERS
from inventra_ai.data_engineering.features.temporal import chronology


def checksum(file: Path) -> str:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def json_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def safe_path(root: Path, *parts: str) -> Path:
    if any(not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", part) for part in parts):
        raise ValueError("Invalid artifact path component")
    root = root.resolve()
    path = root.joinpath(*parts).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Artifact path escapes the configured root")
    return path


def _arrow(frame):
    arrays = {}
    for column, series in frame.items():
        data = [None if pd.isna(value) else value for value in series]
        example = next((value for value in data if value is not None), None)
        if isinstance(example, UUID) or column.endswith("_id") or column == "id":
            arrays[column] = pa.array(
                [str(value) if value is not None else None for value in data],
                type=pa.string(),
            )
        elif column.startswith("unit_") and column.endswith("_price"):
            arrays[column] = pa.array(data, type=pa.decimal128(28, 2))
        elif (
            isinstance(example, Decimal)
            or column.endswith("_quantity")
            or column
            in {
                "quantity_on_hand",
                "quantity_before",
                "quantity_after",
            }
        ):
            arrays[column] = pa.array(data, type=pa.decimal128(28, 3))
        elif column in {
            "date",
            "snapshot_date",
            "confirmed_on",
            "target_end",
            "manufacturing_date",
            "expiry_date",
            "expected_delivery_date",
        }:
            arrays[column] = pa.array(data, type=pa.date32())
        elif column.endswith("_timestamp") or column == "confirmed_at":
            arrays[column] = pa.array(data, type=pa.timestamp("us", tz="UTC"))
        elif column in {
            "future_expiry_exposure",
            "on_time_delivery_indicator",
            "anomaly_label",
            "target_censored",
            "demand_observed",
            "stockout_indicator",
            "weekend_indicator",
        }:
            arrays[column] = pa.array(data, type=pa.bool_())
        else:
            arrays[column] = pa.array(data)
    return pa.table(arrays)


def verify_bundle(path: Path):
    names = {name + ".json" for name in BUILDERS}
    if {file.name for file in path.glob("*.json")} != names:
        raise ValueError("Incomplete artifact bundle")
    manifests = []
    for name in sorted(BUILDERS):
        manifest = json.loads(
            safe_path(path, name + ".json").read_text(encoding="utf-8")
        )
        artifact = safe_path(path, name + ".parquet")
        if (
            manifest["dataset_name"] != name
            or checksum(artifact) != manifest["checksum"]
            or artifact.stat().st_size != manifest["size_bytes"]
            or pq.read_metadata(artifact).num_rows != manifest["row_count"]
        ):
            raise ValueError("Artifact integrity verification failed")
        manifests.append(manifest)
    return manifests


@contextmanager
def stage_bundle(data, config, run_id, source_type, watermark, provenance, now):
    home = safe_path(config.artifact_root, "features", source_type.lower())
    home.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="staging-", dir=home) as folder:
        stage = Path(folder)
        manifests = []
        for name, builder in BUILDERS.items():
            frame, date_column, excluded, targets, target_end = builder(
                data, config.max_rows
            )
            grain = [
                key
                for key in (
                    "id",
                    "purchase_order_item_id",
                    "product_id",
                    "warehouse_id",
                    "batch_id",
                )
                if key in frame
            ]
            frame = frame.sort_values([date_column, *grain]).reset_index(drop=True)
            frame, split = chronology(
                frame,
                date_column,
                config.train_fraction,
                config.validation_fraction,
                target_end,
            )
            frame.insert(0, "source_type", source_type)
            all_dates = frame[date_column].dropna()
            table = _arrow(frame)
            artifact = safe_path(stage, name + ".parquet")
            pq.write_table(table, artifact, compression="zstd", use_dictionary=True)
            digest = checksum(artifact)
            row_count = len(frame)
            identity = json.dumps(
                [
                    name,
                    source_type,
                    SCHEMA_VERSION,
                    provenance.get("source_identity"),
                    digest,
                ],
                separators=(",", ":"),
            )
            id_columns = {
                column for column in frame if column.endswith("_id") or column == "id"
            }
            features = [
                column
                for column in frame
                if column
                not in (
                    excluded
                    | set(targets)
                    | id_columns
                    | {
                        "source_type",
                        "split",
                        "movement_timestamp",
                        "confirmed_at",
                        "date",
                        "snapshot_date",
                        "confirmed_on",
                    }
                )
            ]
            manifests.append(
                {
                    "dataset_name": name,
                    "version": hashlib.sha256(identity.encode()).hexdigest(),
                    "schema_version": SCHEMA_VERSION,
                    "run_id": str(run_id),
                    "source_type": source_type,
                    "source_watermark": watermark,
                    "provenance": provenance,
                    "created_at": now.isoformat(),
                    "row_count": row_count,
                    "size_bytes": artifact.stat().st_size,
                    "columns": {field.name: str(field.type) for field in table.schema},
                    "date_range": [
                        all_dates.min().isoformat(),
                        all_dates.max().isoformat(),
                    ]
                    if row_count
                    else None,
                    "feature_columns": features,
                    "target_columns": targets,
                    "split_boundaries": split,
                    "split_counts": {
                        str(key): int(count)
                        for key, count in frame.split.value_counts().items()
                    },
                    "random_seed": provenance.get("profile", {}).get("seed"),
                    "checksum": digest,
                    "quality_status": "PASSED",
                    "known_limitations": [
                        "Missing and censored outcomes remain unavailable.",
                        "Synthetic data is fictional."
                        if source_type == "SYNTHETIC"
                        else "Operational eligibility requires a captured snapshot.",
                    ],
                }
            )
        versions = "".join(row["version"] for row in manifests)
        identity = hashlib.sha256(f"{versions}:{run_id}".encode()).hexdigest()
        destination = safe_path(home, identity)
        for manifest in manifests:
            manifest["bundle"] = identity
            path = safe_path(stage, manifest["dataset_name"] + ".json")
            path.write_text(
                json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8"
            )
        verify_bundle(stage)
        yield stage, destination, manifests


def publish_bundle(stage: Path, destination: Path, manifests):
    if not destination.exists():
        stage.rename(destination)
    else:
        existing = verify_bundle(destination)
        if {row["checksum"] for row in existing} != {
            row["checksum"] for row in manifests
        }:
            raise ValueError("Existing bundle differs from staged content")
    return verify_bundle(destination)
