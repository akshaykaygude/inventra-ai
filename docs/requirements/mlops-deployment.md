# Deployment requirements
Local developers run Python 3.11, Vite and PostgreSQL 16 with vector on loopback.
The container demo requires private database storage, one migration owner, a ready API
and a same-origin SPA. Separate writable training and read-only inference storage.
Keep dataset manifests versioned, secrets outside Git and optional monitoring private.
Require CI builds, login and transaction smoke tests, persistent restart, telemetry,
verified backups and a disposable restore before release. Roll images back only on
compatible schemas. Public hosting additionally requires TLS, rotated credentials,
restricted ingress, independent security review and recovery drills.
