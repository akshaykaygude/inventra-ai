# Workflow automation requirements

Self-hosted n8n owns recurring triggers. All exports are inactive on import.
An authorized Admin can request manual runs. Scoped machines can submit runs
through the service API or a signed webhook. Application enablement and n8n
activation are separate controls. Schedules use Asia/Kolkata.

| ID | Workflow | Proposed schedule |
| --- | --- | --- |
| WF-001 | Low-stock monitoring | Hourly |
| WF-002 | Expiry monitoring | 08:00 daily |
| WF-003 | Replenishment recommendations | 08:30 daily |
| WF-004 | Supplier delay monitoring | 09:00 daily |
| WF-005 | Inventory anomaly review | Every four hours |
| WF-006 | Data engineering pipeline | 05:00 daily |
| WF-007 | Demand forecasting | 06:00 daily |
| WF-008 | Executive business report | 09:30 daily |
| WF-009 | Model drift monitoring | Monday 07:00 |
| WF-010 | Pending approval reminders | Hourly |

The API must enforce workflow and source permissions, webhook freshness and
replay protection, bounded execution, idempotency, concurrency controls, durable
history, recoverable transient failures, and alert cooldowns. Forecasting must
check successful, recent publication and compatible active models. Advisory agents
must preserve existing human approval requirements. Monitoring must identify
unavailable upstream services and separate model predictions from observed facts.

Keep reports internal by default. Notifications require scoped destinations and
external delivery requires explicit enablement. Automation may never create or
confirm purchase orders, change stock quantities, release quarantined batches,
approve recommendations, retrain or activate models, contact suppliers, or deliver
unauthorized external notifications.
