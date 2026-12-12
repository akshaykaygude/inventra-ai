# Release runbook
1. Review protected CI, software bills of materials, vulnerability findings and
   schema compatibility. Approve immutable image digests. Capture prior digests.
2. Prepare the [private environment](docker-setup-guide.md). For existing valuable
   data stop writers, take [verified backups](backup-restore-guide.md) and restore
   to staging first. Do not use a fresh demo startup as an upgrade procedure.
3. Run stack.py migrate once during a maintenance window. An advisory lock
   rejects another migration job. Check the old revision, target and vector.
   On failure keep traffic stopped and investigate. Never retry a partial data
   conversion without reviewing transaction state.
4. Start compatible images, check stack.py health, inspect status and logs,
   authenticate and check a deep link, scoped inventory and telemetry.
   If unhealthy, keep access private. Check PostgreSQL readiness, permissions,
   migration logs, upstream DNS and the correct deployment environment.
5. For application rollback select previous digests after verifying the current
   schema supports them. Otherwise plan a separately approved staged recovery.
   No release command downgrades data. Recheck health and authorization.

The disabled publish workflow requires ENABLE_PUBLICATION, main, protected
registry approval and a reviewed version. Never reuse a version. Keep packages
private and record the resulting digest. The disabled deployment workflow requires
ENABLE_DEPLOYMENT and a protected demo or staging environment with required human
reviewers. Configure the two approved digest variables without sha256 prefixes,
SCHEMA_COMPATIBLE set to confirmed, pinned SSH known hosts, a restricted release
key and a preconfigured host. Pre-stage the reviewed commit under /srv/inventra
and authenticate the host for private pulls. Keep a written maintenance lock.
Use the manual rollback operation only with the previous compatible pair.
Neither workflow is an authorization to publish or spend money.
