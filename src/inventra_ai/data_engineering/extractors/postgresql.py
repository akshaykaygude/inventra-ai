"""Read-only, repeatable-read source extraction with bounded chunks."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select, text

from inventra_ai.data_engineering.config import PipelineConfig
from inventra_ai.data_engineering.contracts.sources import SOURCES, source_table

Cursor = tuple[datetime, UUID]


class RowLimitExceeded(RuntimeError):
    """The configured memory ceiling was reached."""


@dataclass
class Extracted:
    records: dict[str, list[dict]]
    replace: set[str]
    cursors: dict[str, Cursor]
    captured_at: datetime
    provenance: dict

    @property
    def count(self):
        return sum(map(len, self.records.values()))


def advance(cursors, name, spec, rows):
    if rows and spec.cursor:
        newest = max((row[spec.cursor], row["id"]) for row in rows)
        cursors[name] = max(cursors.get(name, newest), newest)


def operational_extract(
    engine, config: PipelineConfig, old: dict[str, Cursor], incremental
):
    records, replace = {}, set()
    cursors = dict(old) if incremental else {}
    count = 0
    with engine.connect().execution_options(
        isolation_level="REPEATABLE READ"
    ) as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            captured_at = connection.scalar(text("SELECT transaction_timestamp()"))
            for name, spec in SOURCES.items():
                table = source_table(name)
                query = select(*(table.c[column] for column in spec.columns))
                if incremental and name in old and spec.cursor:
                    marker = table.c[spec.cursor]
                    query = query.where(
                        marker >= old[name][0] - timedelta(hours=config.overlap_hours)
                    ).order_by(marker, table.c.id)
                else:
                    replace.add(name)
                    query = query.order_by(table.c.id)
                rows = records[name] = []
                with connection.execution_options(yield_per=config.chunk_size).execute(
                    query
                ) as result:
                    for chunk in result.mappings().partitions(config.chunk_size):
                        count += len(chunk)
                        if count > config.max_rows:
                            raise RowLimitExceeded(
                                "Source extraction exceeded configured row limit"
                            )
                        rows.extend(map(dict, chunk))
                advance(cursors, name, spec, rows)
    return Extracted(
        records,
        replace,
        cursors,
        captured_at,
        {
            "adapter": "postgresql",
            "snapshot": "repeatable_read",
        },
    )


def synthetic_extract(simulation, config, old, incremental):
    records, replace = {}, set()
    cursors = dict(old) if incremental else {}
    for name, spec in SOURCES.items():
        rows = simulation.records[name]
        if incremental and name in old and spec.cursor:
            start = old[name][0] - timedelta(hours=config.overlap_hours)
            rows = [row for row in rows if row[spec.cursor] >= start]
        else:
            replace.add(name)
        records[name] = rows
        advance(cursors, name, spec, rows)
    return Extracted(
        records, replace, cursors, simulation.captured_at, simulation.provenance
    )
