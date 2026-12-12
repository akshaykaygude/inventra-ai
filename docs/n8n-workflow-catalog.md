# n8n workflow catalog

The ten schedules and supported scopes are described in
[the requirements](requirements/workflow-automation.md). The exports use the
synthetic scope by default. Operations staff must configure the approved source
and request fields for each node before use.

| Workflow | Required setup or output |
| --- | --- |
| WF-001 | Operational reorder policies and eligible stock. Internal alerts. |
| WF-002 | Operational batch inventory and expiry policy. Internal alerts. |
| WF-003 | Product and warehouse UUIDs, plus a configured review owner for service runs. |
| WF-004 | Operational confirmed and partially received orders. Actual overdue items. |
| WF-005 | Bounded inference subjects and eligible anomaly artifacts. |
| WF-006 | Explicit approved read-only operational source URL and pipeline profile, or the opt-in synthetic fixture. |
| WF-007 | Bounded forecast subjects, approved active model, compatible current features. |
| WF-008 | Source-specific deterministic KPIs and internal snapshot. |
| WF-009 | Active models and sufficient reference and current observations. |
| WF-010 | Unexpired pending approval requests. Only the owner receives reminders. |

A missing source, model, profile, or subject can produce a skipped run. Each run
returns an Inventra ID and can record the n8n execution ID. Workflow schedules
use Asia/Kolkata. A missed schedule is not backfilled automatically.
