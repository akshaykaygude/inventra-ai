# MLflow
Local tracking uses tracking_root/tracking.db and file artifacts. The training
profile selects the private server through INVENTRA_TRACKING. Run the core stack
first, then start tracking and invoke an explicit trainer command.

```sh
docker compose --env-file deployment/private/demo.env --profile training up -d --wait mlflow
docker compose --env-file deployment/private/demo.env --profile training run --rm trainer python -m inventra_ai.ml.cli validate --source SYNTHETIC
```

Non-baseline training records the run. Compare the source/family experiment,
dataset version, internal training ID,
seed, validation and holdout metrics and evaluation.json SHA-256. MLflow stores
SQLite and proxied artifacts under /tracking. Keep a single server and consistent
snapshots. Restrict access to trusted containers since no authentication gateway
is supplied. PostgreSQL remains authoritative for deployment decisions.
