# Data pipeline runbook

Follow the [README setup and CLI examples](../README.md#data-engineering). Apply the migrations to the intended analytics database first. Use a read-only operational source role. For a smoke test, run the fixture profile against a disposable database and point the artifact root at a temporary directory. Run full, then incremental with the same fixture and config. Compare analytical counts and dataset versions and verify the bundle with the quality command.

Use the run ID to inspect status, quality checks and counts from the Admin API. Critical schema, referential, arithmetic and reconciliation failures prevent publication. Freshness and short coverage create warnings. A concurrent invocation exits busy. After the advisory lock is reacquired, a run left RUNNING by a terminated process becomes ABANDONED.

Fix data or configuration at the source and retry. Use a full refresh for changes outside the replay overlap or when switching source identity. A source switch rebuilds facts without carrying over captures from the previous database. A failed database transaction preserves the prior published rows and watermarks. A crash after artifact rename can leave an unregistered bundle. Use the database registry to identify consumable bundles and retain registered artifacts. Restore damaged registered artifacts from a verified backup before retrying, or use a fresh validation environment to reproduce their contents.

Migration rollback is a disposable-database exercise. Keep generated data under the ignored artifact directories.
