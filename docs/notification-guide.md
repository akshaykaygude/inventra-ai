# Automation notifications

In-app notification rows are stored with their owning Admin and source.
Preferences control future deliveries. Unread state can be changed by the
owner. Acknowledging an alert records receipt separately from any approval
decision. Approval reminders are created only for pending, unexpired requests.

Expiry alerts use critical severity for expired stock and high severity for
critical-expiry stock. Other review alerts default to warning. Approval
reminders use informational severity. The fingerprint and cooldown prevent
repeated notices for the same workflow, source, entity and recipient.
Escalation may generate a new notice before cooldown expires.

The optional SMTP adapter supports TLS or STARTTLS and destination aliases
resolved against server settings. External delivery is disabled by default.
When external delivery is explicitly enabled, a workflow may queue mail only
for its configured destination alias. A separate operator command,
`python -m inventra_ai.automation.cli dispatch-email`, processes committed
intents. SMTP outcomes can be uncertain after transmission. Reconcile
`SENDING` and `UNCERTAIN` rows before any resubmission.
