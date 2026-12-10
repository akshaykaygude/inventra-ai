"""Explore immutable, registered Parquet artifacts."""

from itertools import combinations
from uuid import UUID

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select

from inventra_ai.analytics.statistics.describe import correlation, describe
from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.data_engineering.datasets.artifacts import safe_path, verify_bundle
from inventra_ai.services.catalog import CatalogNotFound, CatalogValidationError


def explore(repo, dataset_id: UUID):
    table = a.dataset_versions.c
    row = (
        repo.session.execute(
            select(
                table.dataset_name,
                table.manifest,
                table.checksum,
                table.version,
                table.row_count,
            ).where(table.id == dataset_id, table.source_type == repo.source)
        )
        .mappings()
        .first()
    )
    if row is None:
        raise CatalogNotFound("Dataset version not found for this source")
    if row["row_count"] > repo.config.max_analysis_rows:
        raise CatalogValidationError("Dataset exceeds the exploration row limit")
    manifest = row["manifest"]
    name = row["dataset_name"]
    try:
        folder = safe_path(
            repo.config.artifact_root,
            "features",
            repo.source.lower(),
            manifest["bundle"],
        )
        verified = next(m for m in verify_bundle(folder) if m["dataset_name"] == name)
        for key in ("checksum", "version", "row_count"):
            if verified[key] != row[key]:
                raise ValueError("Registered dataset mismatch")
        if verified["source_type"] != repo.source:
            raise ValueError("Registered source mismatch")
        table_data = pq.read_table(safe_path(folder, name + ".parquet"))
    except (OSError, KeyError, ValueError, StopIteration, pa.ArrowException):
        raise CatalogValidationError("Dataset artifact verification failed") from None
    frame = table_data.to_pandas()
    if repo.filters.training_only:
        frame = frame.loc[frame["split"] == "train"]
    candidates = [
        field.name
        for field in table_data.schema
        if (
            pa.types.is_integer(field.type)
            or pa.types.is_floating(field.type)
            or pa.types.is_decimal(field.type)
        )
        and not field.name.endswith("_price")
    ]
    dimensions = [field for field in ("currency", "unit_of_measure") if field in frame]
    slices = (
        frame.groupby(dimensions, dropna=False, observed=True, sort=True)
        if dimensions
        else [((), frame)]
    )
    numeric = []
    for key, subset in slices:
        numeric.append(
            {
                "scope": dict(zip(dimensions, key, strict=True)),
                "distributions": {
                    field: describe(subset[field], repo.config.min_samples)
                    for field in candidates
                },
                "correlations": [
                    {"left": left, "right": right}
                    | correlation(subset[left], subset[right], repo.config.min_samples)
                    for left, right in combinations(candidates[:12], 2)
                ],
            }
        )
    categoricals = {
        field: {
            str(key): int(count)
            for key, count in frame[field].value_counts(dropna=False).head(20).items()
        }
        for field in frame
        if field in {"split", "unit_of_measure", "currency", "transaction_type"}
        or pa.types.is_boolean(table_data.schema.field(field).type)
    }
    date_column = next(
        (
            field
            for field in ("date", "snapshot_date", "confirmed_on")
            if field in frame
        ),
        None,
    )
    days = frame[date_column].dropna() if date_column else []
    return {
        "dataset_id": dataset_id,
        "dataset_name": name,
        "version": row["version"],
        "source_type": repo.source,
        "sha256": row["checksum"],
        "dataset_run_id": verified["run_id"],
        "dataset_source_identity": verified.get("provenance", {}).get(
            "source_identity"
        ),
        "split_counts": verified["split_counts"],
        "analysis_scope": "training_partition"
        if repo.filters.training_only
        else "full_exploration",
        "rows": len(frame),
        "columns": dict(verified["columns"]),
        "missing_counts": {k: int(v) for k, v in frame.isna().sum().items()},
        "duplicate_rows": int(frame.duplicated().sum()),
        "date_range": [days.min(), days.max()] if len(days) else None,
        "observed_dates": len(days.unique()) if len(days) else 0,
        "categorical_distributions": categoricals,
        "numeric_by_group": numeric,
        "target_distributions": {
            name: categoricals.get(name)
            or [
                {"scope": group["scope"], "summary": group["distributions"].get(name)}
                for group in numeric
            ]
            for name in verified["target_columns"]
        },
        "quality_status": verified["quality_status"],
        "observations": verified["known_limitations"],
    }
