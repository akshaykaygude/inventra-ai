"""Execute a recoverable analytics run and publish consistent metadata."""

import hashlib
import json
import logging
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.data_engineering.config import SCHEMA_VERSION
from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.data_engineering.datasets.artifacts import (
    json_value,
    publish_bundle,
    safe_path,
    stage_bundle,
    verify_bundle,
)
from inventra_ai.data_engineering.extractors.postgresql import (
    RowLimitExceeded,
    operational_extract,
    synthetic_extract,
)
from inventra_ai.data_engineering.loaders import postgresql as loader
from inventra_ai.data_engineering.synthetic.generator import generate
from inventra_ai.data_engineering.transformers.star import transform
from inventra_ai.data_engineering.validators.quality import (
    Quality,
    QualityFailure,
    clean,
    validate_source,
)

LOCK = 967486123
LOGGER = logging.getLogger(__name__)


class PipelineBusy(RuntimeError):
    """Another run currently owns the analytics publication lock."""


class PipelineFailed(RuntimeError):
    """Safe API and CLI failure message with a persisted run ID."""


class SourceIdentityChanged(RuntimeError):
    """A different source requires a full refresh."""


def _quality(connection, quality, run_id):
    if quality.checks:
        connection.execute(
            a.data_quality_results.insert(),
            [{"id": uuid4(), "run_id": run_id, **row} for row in quality.checks],
        )


def _cursors(connection, source):
    table = a.pipeline_watermarks
    rows = connection.execute(
        select(table).where(table.c.source_type == source)
    ).mappings()
    return {row["source_table"]: (row["cursor_at"], row["cursor_id"]) for row in rows}


def _write_cursors(connection, cursors, source, *, full):
    table = a.pipeline_watermarks
    if full:
        connection.execute(table.delete().where(table.c.source_type == source))
    for name, (stamp, key) in cursors.items():
        stmt = insert(table).values(
            source_type=source, source_table=name, cursor_at=stamp, cursor_id=key
        )
        connection.execute(
            stmt.on_conflict_do_update(
                index_elements=["source_type", "source_table"],
                set_={"cursor_at": stamp, "cursor_id": key},
            )
        )


def _versions(connection, manifests, run_id, now):
    for manifest in manifests:
        table = a.dataset_versions
        stmt = (
            insert(table)
            .values(
                id=uuid4(),
                run_id=run_id,
                dataset_name=manifest["dataset_name"],
                version=manifest["version"],
                source_type=manifest["source_type"],
                schema_version=SCHEMA_VERSION,
                checksum=manifest["checksum"],
                row_count=manifest["row_count"],
                size_bytes=manifest["size_bytes"],
                created_at=now,
                manifest=manifest,
            )
            .on_conflict_do_nothing(constraint="uq_dataset_version")
        )
        connection.execute(stmt)


def _publish(connection, config, source_type, stage, destination, manifests):
    table = a.dataset_versions
    existing = connection.scalars(
        select(table.c.manifest).where(
            table.c.source_type == source_type,
            table.c.version.in_([row["version"] for row in manifests]),
        )
    ).all()
    if len(existing) == len(manifests):
        for bundle in {row["bundle"] for row in existing}:
            verify_bundle(
                safe_path(config.artifact_root, "features", source_type.lower(), bundle)
            )
        return existing
    return publish_bundle(stage, destination, manifests)


def _fingerprint(source_type, source_engine, profile):
    if source_type == "SYNTHETIC":
        identity = repr(profile)
    else:
        url = source_engine.url
        identity = f"{url.host}:{url.port or 5432}/{url.database}"
    return hashlib.sha256(identity.encode()).hexdigest()


def _record(message, **detail):
    LOGGER.info(
        json.dumps({"event": message, **detail}, default=json_value, sort_keys=True)
    )


def _reason(error):
    if isinstance(error, SourceIdentityChanged):
        return "SOURCE_IDENTITY_CHANGED"
    if isinstance(error, QualityFailure):
        return "CRITICAL_QUALITY_FAILURE"
    if isinstance(error, RowLimitExceeded):
        return "ROW_LIMIT_EXCEEDED"
    if isinstance(error, SQLAlchemyError):
        return "DATABASE_OPERATION_FAILED"
    return "PIPELINE_STAGE_FAILED"


def _checks(frames, extracted, config, quality, sim):
    rows = frames["stock_movements"]
    stamps = rows.created_at
    history = (max(stamps) - min(stamps)).days if len(stamps) else 0
    quality.record(
        "coverage.stock_history",
        int(history < config.coverage_warning_days),
        warning=True,
    )
    latest = max(stamps, default=None)
    age = (extracted.captured_at - latest).days if latest is not None else None
    quality.record(
        "freshness.stock_history",
        int(age is None or age > config.freshness_warning_days),
        warning=True,
    )
    if sim:
        quality.record(
            "synthetic.explicit_anomaly_labels", int(not sim.anomalies), warning=True
        )


def _validate_facts(data, quality):
    for table in (*a.DIMENSIONS, *a.FACTS):
        frame = data.tables[table.name]
        keys = [
            column.name for column in table.primary_key if column.name != "source_type"
        ]
        quality.record(
            f"{table.name}.grain",
            int(
                (
                    frame.duplicated(keys, keep=False) | frame[keys].isna().any(axis=1)
                ).sum()
            ),
        )
    quality.require_valid()


def _recover(connection):
    connection.execute(
        update(a.pipeline_runs)
        .where(a.pipeline_runs.c.status == "RUNNING")
        .values(
            status="ABANDONED",
            completed_at=func.clock_timestamp(),
            failure_reason="INTERRUPTED_RUN",
        )
    )


def run(
    engine,
    config,
    source_type,
    *,
    source_engine=None,
    profile=None,
    incremental=False,
    timezone_name="Asia/Kolkata",
):
    if source_type == "OPERATIONAL" and source_engine is None:
        raise ValueError("Operational extraction requires an explicit source database")
    if source_type == "SYNTHETIC" and profile is None:
        raise ValueError("Synthetic extraction requires a simulation profile")
    run_id, started = uuid4(), datetime.now(UTC)
    quality = Quality()
    counts = dict(extracted_rows=0, transformed_rows=0, loaded_rows=0, rejected_rows=0)
    fingerprint = _fingerprint(source_type, source_engine, profile)
    with engine.connect() as connection:
        lock = connection.scalar(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK}
        )
        connection.commit()
        if not lock:
            raise PipelineBusy("Another analytics pipeline is running")
        try:
            with connection.begin():
                _recover(connection)
                connection.execute(
                    a.pipeline_runs.insert().values(
                        id=run_id,
                        source_type=source_type,
                        pipeline_name="incremental" if incremental else "full",
                        status="RUNNING",
                        started_at=started,
                        schema_version=SCHEMA_VERSION,
                        provenance={"source_identity": fingerprint},
                        **counts,
                    )
                )
            _record("pipeline_started", run_id=run_id, source_type=source_type)
            try:
                with connection.begin():
                    last = connection.scalar(
                        select(a.pipeline_runs.c.provenance)
                        .where(
                            a.pipeline_runs.c.status == "SUCCESS",
                            a.pipeline_runs.c.source_type == source_type,
                        )
                        .order_by(a.pipeline_runs.c.completed_at.desc())
                        .limit(1)
                    )
                    source_changed = bool(
                        last and last["source_identity"] != fingerprint
                    )
                    if incremental and source_changed:
                        raise SourceIdentityChanged
                    old = _cursors(connection, source_type) if incremental else {}
                    sim = (
                        generate(profile, config.max_rows)
                        if source_type == "SYNTHETIC"
                        else None
                    )
                    extracted = (
                        synthetic_extract(sim, config, old, incremental)
                        if sim
                        else operational_extract(
                            source_engine, config, old, incremental
                        )
                    )
                    counts["extracted_rows"] = extracted.count
                    merged = loader.merge_source(
                        connection, extracted, source_type, config
                    )
                    frames = clean(merged, quality)
                    validate_source(frames, quality)
                    _checks(frames, extracted, config, quality, sim)
                    data = transform(
                        frames,
                        quality,
                        extracted.captured_at,
                        timezone_name,
                        config.max_rows,
                        sim,
                    )
                    if not source_changed:
                        loader.captured_history(
                            connection, data, source_type, config.max_rows
                        )
                    _validate_facts(data, quality)
                    counts["transformed_rows"] = sum(map(len, data.tables.values()))
                    counts["loaded_rows"] = loader.load(
                        connection,
                        data,
                        source_type,
                        config,
                        full=not incremental,
                        quality=quality,
                    )
                    loader.write_cache(connection, extracted, source_type, config)
                    provenance = extracted.provenance | {"source_identity": fingerprint}
                    watermark = {
                        name: [stamp.isoformat(), str(key)]
                        for name, (stamp, key) in extracted.cursors.items()
                    }
                    now = datetime.now(UTC)
                    with stage_bundle(
                        data, config, run_id, source_type, watermark, provenance, now
                    ) as staged:
                        manifests = _publish(connection, config, source_type, *staged)
                    _versions(connection, manifests, run_id, now)
                    _write_cursors(
                        connection, extracted.cursors, source_type, full=not incremental
                    )
                    _quality(connection, quality, run_id)
                    connection.execute(
                        update(a.pipeline_runs)
                        .where(a.pipeline_runs.c.id == run_id)
                        .values(
                            status="SUCCESS",
                            completed_at=datetime.now(UTC),
                            provenance=provenance,
                            watermark=watermark,
                            **counts,
                        )
                    )
                _record("pipeline_succeeded", run_id=run_id, **counts)
                return {
                    "run_id": str(run_id),
                    **counts,
                    "source_counts": {
                        name: len(frame) for name, frame in frames.items()
                    },
                    "analytical_counts": {
                        name: len(frame) for name, frame in data.tables.items()
                    },
                    "dataset_versions": manifests,
                    "quality_checks": len(quality.checks),
                    "quality_warnings": sum(
                        not row["passed"] for row in quality.checks
                    ),
                    "seconds": round((datetime.now(UTC) - started).total_seconds(), 3),
                }
            except Exception as error:
                reason = _reason(error)
                counts["loaded_rows"] = 0
                counts["rejected_rows"] = max(
                    (
                        row["affected_rows"]
                        for row in quality.checks
                        if row["severity"] == "CRITICAL"
                    ),
                    default=0,
                )
                with connection.begin():
                    _quality(connection, quality, run_id)
                    connection.execute(
                        update(a.pipeline_runs)
                        .where(a.pipeline_runs.c.id == run_id)
                        .values(
                            status="FAILED",
                            completed_at=datetime.now(UTC),
                            failure_reason=reason,
                            **counts,
                        )
                    )
                _record("pipeline_failed", run_id=run_id, reason=reason)
                raise PipelineFailed(f"{reason} ({run_id})") from None
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK})
            connection.commit()
