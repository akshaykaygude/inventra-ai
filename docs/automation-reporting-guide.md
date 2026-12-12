# Automation reports

WF-008 stores source-scoped deterministic analytics snapshots internally.
Reports have a run ID, source, type, timestamp, and content checksum. The
snapshot includes the reporting period and publication freshness. Missing
forecast, anomaly, and pending-recommendation sections are reported as partial.

Download a stored snapshot from `/api/v1/automation/reports/{report_id}/download`
with explicit source and `format_name=json`, `csv`, or `xlsx`. CSV and XLSX use
the existing analytics cell escaping. Report access depends on the run owner.
Downloads use UUID routes and do not accept a filesystem path.
