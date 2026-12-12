# Recovery procedure
Quiesce writers and record the release digest, migration head and source inventory.
Use a private encrypted filesystem and a restricted account. On Windows restrict
the directory ACL before use. Run from the repository root.

```sh
python deployment/scripts/backup.py
python deployment/scripts/backup.py --restore backups/REPLACE.dump
```

Replace REPLACE with the timestamp printed at backup. For native PostgreSQL append
--local to each command and set PGHOST, PGPORT, PGUSER and PGDATABASE. Use a
protected password file and matching PostgreSQL client tools. Each custom dump has
a SHA-256 sidecar. Store a trusted copy separately. The list check detects an
unreadable archive. Restore only trusted archives. A new random database is created
from template0 and the restore runs in one transaction. Recreate any required
roles on a replacement server first. Confirm vector, Alembic head, record counts,
JWT login and representative source-scoped reads. Keep the original intact. A
failed restore can leave an empty disposable target. Default retention is indefinite.
Only supply --retain-days N on backup after explicit approval of that deletion policy.

For a new disposable local inventra_release_026 database run migrate.py then
drill.py from deployment/scripts using matching PG variables and Inventra settings.
The drill seeds a fictional category and Admin, checks an unauthorized request,
authenticates on the restored copy and parses the metrics response.

Database archives exclude other volumes. With writers stopped, separately snapshot
datasets, models, tracking, n8n and the deployment revision. Dump workflow-db
with pg_dump -Fc -U workflows -d workflows. Escrow the matching n8n encryption
key, role credentials and private configuration separately. Restore into fresh
volumes with original ownership. Verify manifest hashes with verify_bundle and
model checksums against the restored database before inference. Restore the
entire MLflow SQLite directory and artifacts together, then reopen a known run.
Restore workflows into an isolated database with outbound access and schedules
disabled. Verify decryption before cutover. Test the new stack privately and
obtain approval before switching traffic. Measure each drill independently.
