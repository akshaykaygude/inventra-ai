"""Bounded in-memory CSV and Excel snapshots."""

import csv
import json
import re
from decimal import Decimal
from io import BytesIO, StringIO
from uuid import UUID

from openpyxl import Workbook

from inventra_ai.analytics.services.reporting import run_report, wire
from inventra_ai.services.catalog import CatalogValidationError

REPORTS = {
    "executive": ("kpis", "Executive KPIs"),
    "sales": ("sales/summary", "Sales summary"),
    "inventory": ("inventory/summary", "Inventory"),
    "expiry": ("expiry/summary", "Expiry exposure"),
    "supplier": ("suppliers/performance", "Supplier performance"),
    "procurement": ("procurement/summary", "Procurement"),
    "abc-xyz": ("segmentation/abc-xyz", "ABC XYZ"),
    "slow-moving": ("inventory/slow-moving", "Stock inactivity"),
    "dead-stock": ("inventory/dead-stock", "Dead stock candidates"),
}
UNSAFE_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def safe_cell(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (list, dict)):
        value = json.dumps(wire(value), ensure_ascii=False, sort_keys=True)
    if isinstance(value, str):
        value = UNSAFE_CONTROLS.sub("", value)
        leading = value.lstrip().lstrip("\ufeff").lstrip()
        if value.startswith(("\t", "\r", "\n")) or leading.startswith(
            ("=", "+", "-", "@")
        ):
            return "'" + value
    return value


def export(repo, report_type, format_name):
    path, sheet = REPORTS[report_type]
    data = run_report(repo, path, paginate=False)
    if path == "kpis":
        rows = [
            {"metric_group": group, **entry}
            for group, entries in data.items()
            if isinstance(entries, list)
            for entry in entries
        ]
    else:
        rows = data["items"]
    if len(rows) > repo.config.max_export_rows:
        raise CatalogValidationError("Export row limit exceeded. Narrow the filters.")
    metadata = wire(
        {
            "source_type": repo.source,
            "date_from": repo.start,
            "date_to": repo.end,
            "data_freshness": repo.freshness.status,
            "last_success_at": repo.freshness.last_success_at,
            "observed_through": repo.freshness.observed_through,
        }
    )
    fields = list(dict.fromkeys(field for row in rows for field in row))
    if format_name == "csv":
        stream = StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow([*metadata, *fields])
        for row in rows or [{}]:
            writer.writerow(
                [safe_cell(v) for v in metadata.values()]
                + [safe_cell(row.get(field)) for field in fields]
            )
        return stream.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8"
    buffer = BytesIO()
    workbook = Workbook(write_only=True)
    details = workbook.create_sheet("Report metadata")
    details.append(["Field", "Value"])
    for field, value in metadata.items():
        details.append([field, safe_cell(value)])
    target = workbook.create_sheet(sheet)
    target.append(fields or ["Result"])
    for row in rows:
        target.append([safe_cell(row.get(field)) for field in fields])
    workbook.save(buffer)
    return (
        buffer.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
