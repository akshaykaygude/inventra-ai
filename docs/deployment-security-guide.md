# Deployment security
The demo initializer draws separate URL-safe secrets from 48 random bytes each.
It writes deployment/private/demo.env exclusively. Do not echo Compose config,
inspect environment values in shared logs, commit credentials or pass them as
build arguments. On Windows restrict that directory with filesystem ACLs.
Provision operational secrets from a vault. Rotate the development Admin password
and JWT key before any external use. Rotation invalidates existing tokens.
Change existing database roles explicitly during coordinated rotation. Editing the
initialization environment cannot change a persisted PostgreSQL password.

The API uses an unprivileged database login owning the demo database. A separate
bootstrap role installs vector. Split owner, migration and DML grants before public
hosting. Mount scoped INVENTRA_AUTOMATION_CREDENTIALS entries with hashed secrets,
expiry and permissions only for authorized integration tests. Keep webhook secrets,
provider keys and SMTP credentials absent by default. Preserve n8n encryption keys
with encrypted backups. Never use the demo editor on a public interface.

Nginx serves static assets and API v1 under one origin. Machine routes and metrics
are blocked. Body limit is 17 MiB, above the supported 16 MiB document ceiling.
Verify authenticated blob downloads and CSP after changes. Apply the TLS example
at a trusted ingress only with valid certificates. Pin reviewed image digests for
release. The demo uses some mutable tags and dependency ranges. Trivy reports and
SBOMs require human review and a recorded decision before external distribution.
