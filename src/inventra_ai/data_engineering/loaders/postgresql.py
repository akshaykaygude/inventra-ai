"""Source staging, analytics upserts and reconciliation."""

from itertools import islice
from uuid import UUID

import pandas as pd
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.data_engineering.datasets.artifacts import json_value
from inventra_ai.data_engineering.extractors.postgresql import RowLimitExceeded


def chunks(iterable, size):
    values = iter(iterable)
    while batch := list(islice(values, size)):
        yield batch


def merge_source(connection, delta, source_type, config):
    merged = {key: {} for key in delta.records}
    query = select(a.source_records.c.source_table, a.source_records.c.payload).where(
        a.source_records.c.source_type == source_type,
        a.source_records.c.source_table.not_in(delta.replace),
    )
    count = 0
    with connection.execute(
        query.execution_options(yield_per=config.chunk_size)
    ) as result:
        for name, row in result:
            count += 1
            if count > config.max_rows:
                raise RowLimitExceeded("Source cache exceeded configured row limit")
            merged[name][UUID(row["id"])] = row
    for name, rows in delta.records.items():
        # Each source snapshot emits a UUID once. Cross-run overlap is expected.
        if len({row["id"] for row in rows}) != len(rows):
            from inventra_ai.data_engineering.validators.quality import QualityFailure

            raise QualityFailure("DUPLICATE_SOURCE_IDENTIFIERS")
        merged[name].update((row["id"], row) for row in rows)
    if sum(map(len, merged.values())) > config.max_rows:
        raise RowLimitExceeded("Merged sources exceeded configured row limit")
    return {name: list(rows.values()) for name, rows in merged.items()}


def _upsert(connection, table, records, size):
    count = 0
    keys = [key.name for key in table.primary_key]
    for batch in chunks(records, min(size, 30000 // len(table.c))):
        statement = insert(table).values(batch)
        replace = {key: statement.excluded[key] for key in batch[0] if key not in keys}
        statement = (
            statement.on_conflict_do_update(index_elements=keys, set_=replace)
            if replace
            else statement.on_conflict_do_nothing(index_elements=keys)
        )
        connection.execute(statement)
        count += len(batch)
    return count


def write_cache(connection, delta, source_type, config):
    if delta.replace:
        connection.execute(
            delete(a.source_records).where(
                a.source_records.c.source_type == source_type,
                a.source_records.c.source_table.in_(delta.replace),
            )
        )
    rows = (
        {
            "source_type": source_type,
            "source_table": name,
            "id": row["id"],
            "payload": {key: json_value(value) for key, value in row.items()},
        }
        for name, records in delta.records.items()
        for row in records
    )
    _upsert(connection, a.source_records, rows, config.chunk_size)


def _values(frame, source_type, table):
    for row in frame.to_dict(orient="records"):
        normalized = {
            key: None if pd.isna(value) else value for key, value in row.items()
        }
        if "source_type" in table.c:
            normalized["source_type"] = source_type
        yield normalized


def captured_history(connection, data, source_type, max_rows):
    if source_type != "OPERATIONAL":
        return
    for table in (a.fact_inventory_daily_snapshot, a.fact_batch_expiry_snapshot):
        query = (
            select(table)
            .where(
                table.c.source_type == source_type,
                table.c.history_kind == "CAPTURED",
                table.c.date < data.coverage_end,
            )
            .limit(max_rows + 1)
        )
        old = pd.DataFrame(connection.execute(query).mappings().all())
        if len(old) > max_rows:
            raise RowLimitExceeded("Captured history exceeded configured row limit")
        if old.empty:
            continue
        frame = data.tables[table.name]
        keys = [
            column.name for column in table.primary_key if column.name != "source_type"
        ]
        frame = pd.concat(
            [frame, old[frame.columns]], ignore_index=True
        ).drop_duplicates(
            keys,
            keep="last",
        )
        if len(frame) > max_rows:
            raise RowLimitExceeded("Historical facts exceeded configured row limit")
        data.tables[table.name] = frame


def load(connection, data, source_type, config, *, full, quality):
    # Rebuild derived aggregates when mutable sources can retract rows.
    rebuild = {
        a.fact_daily_demand.name,
        a.fact_inventory_daily_snapshot.name,
        a.fact_batch_expiry_snapshot.name,
    }
    for table in reversed((*a.DIMENSIONS, *a.FACTS)):
        if "source_type" in table.c and (full or table.name in rebuild):
            connection.execute(delete(table).where(table.c.source_type == source_type))
    count = 0
    for table in (*a.DIMENSIONS, *a.FACTS):
        frame = data.tables[table.name]
        count += _upsert(
            connection, table, _values(frame, source_type, table), config.chunk_size
        )
        if "source_type" in table.c:
            actual = connection.scalar(
                select(func.count())
                .select_from(table)
                .where(
                    table.c.source_type == source_type,
                )
            )
            quality.record(f"{table.name}.loaded_count", abs(actual - len(frame)))
    quality.require_valid()
    return count
