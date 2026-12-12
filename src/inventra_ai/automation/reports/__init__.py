"""Render persisted report snapshots without accepting filesystem paths."""

from csv import writer
from io import BytesIO, StringIO
from json import dumps

from openpyxl import Workbook

from inventra_ai.analytics.reports.export import safe_cell


def render(contents, format_name):
    if format_name == "json":
        return dumps(contents, sort_keys=True).encode(), "application/json"
    rows = [(safe_cell(key), safe_cell(value)) for key, value in contents.items()]
    if format_name == "csv":
        stream = StringIO(newline="")
        csv = writer(stream)
        csv.writerow(("Section", "Value"))
        csv.writerows(rows)
        return stream.getvalue().encode("utf-8-sig"), "text/csv"
    buffer = BytesIO()
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Report")
    sheet.append(("Section", "Value"))
    for section, value in rows:
        sheet.append((section, value))
    workbook.save(buffer)
    return buffer.getvalue(), (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
