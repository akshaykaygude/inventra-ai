#!/bin/sh
# Ephemeral GitHub runner only. No external automation credentials.
set -eu
test "$GITHUB_ACTIONS" = true
stack() { python deployment/scripts/stack.py "$@"; }
dc() { docker compose --env-file deployment/private/demo.env "$@"; }
stack init
stack validate
docker build -f - . <<'EOF'
FROM alpine:3.23
RUN --mount=type=bind,target=/context cd /context && test -f migrations/env.py && test -f frontend/package-lock.json && test ! -e deployment/private/demo.env && test ! -e frontend/node_modules && test ! -e data && test ! -e artifacts && test ! -e .git
EOF
stack build
docker image inspect inventra-backend:local inventra-web:local --format '{{.Id}} {{.Size}}'
dc --profile monitoring run --rm --no-deps --entrypoint promtool prometheus check config /etc/prometheus/prometheus.yml
# Restrict the fixture override to this ephemeral run.
cat > deployment/private/ci.yaml <<'EOF'
services:
  api:
    environment:
      INVENTRA_AUTOMATION_ENABLED: "true"
EOF
export COMPOSE_FILE="compose.yaml:deployment/private/ci.yaml"
start=$(date +%s)
stack up
echo "Startup seconds: $(($(date +%s)-start))"
stack health
dc exec -T web nginx -t
test "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/metrics)" = 404
test "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/v1/auth/me)" = 401
dc exec -T api python -c "import urllib.request; assert b'inventra_database_up 1.0' in urllib.request.urlopen('http://localhost:8000/metrics').read()"
export INVENTRA_E2E_URL=http://127.0.0.1:8080
export INVENTRA_E2E_ADMIN_EMAIL=ci-admin@example.com
export INVENTRA_E2E_ADMIN_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(40))')"
dc exec -T -e INVENTRA_E2E_ADMIN_PASSWORD -e INVENTRA_E2E_ADMIN_EMAIL api python - <<'PY'
import os
from inventra_ai.core.config import Settings
from inventra_ai.services.auth import initialize_admin
from inventra_ai.db.session import create_db_engine, create_session_factory
with create_session_factory(create_db_engine(Settings()))() as session:
    initialize_admin(session, os.environ["INVENTRA_E2E_ADMIN_EMAIL"],
                     "Fictional CI", os.environ["INVENTRA_E2E_ADMIN_PASSWORD"])
PY
(cd frontend && npm run e2e)
stack backup
python deployment/scripts/backup.py --restore backups/*.dump
dc restart db
dc up -d --wait --no-deps db
stack health
test "$(dc exec -T db psql -U postgres -d inventra -Atc 'select count(*) from admins')" = 1
dc --profile monitoring up -d --wait --wait-timeout 240 --no-deps prometheus grafana
dc exec -T grafana sh -c 'wget -qO- http://127.0.0.1:3000/api/health'
python - <<'PY'
import base64, json
from pathlib import Path
from urllib.request import Request, urlopen
env=dict(line.split("=",1) for line in Path("deployment/private/demo.env").read_text().splitlines())
auth=base64.b64encode(("admin:"+env["GRAFANA_PASSWORD"]).encode()).decode()
def fetch(path):
    request=Request("http://127.0.0.1:3000/api/"+path,headers={"Authorization":"Basic "+auth})
    return json.load(urlopen(request,timeout=10))
for index in range(6):
    assert fetch("dashboards/uid/inventra-"+str(index))["dashboard"]["panels"]
result=fetch("datasources/proxy/uid/inventra/api/v1/query?query=inventra_database_up")
assert result["data"]["result"][0]["value"][1]=="1"
print("Six dashboards and live Prometheus database sample verified")
PY
tracking_ready() {
  if ! dc --profile training up -d --wait --wait-timeout 240 mlflow; then
    dc --profile training logs --tail 40 mlflow
    docker inspect --format '{{.State.OOMKilled}} {{json .State.Health}}' "$(dc --profile training ps -aq mlflow)"
    exit 1
  fi
}
tracking_ready
dc --profile training run --rm --no-deps -T trainer python - <<'PY'
from inventra_ai.ml.training.tracking import track
from types import SimpleNamespace
from pathlib import Path
from uuid import uuid4
track(SimpleNamespace(tracking_root=Path("/tmp/runs"),seed=1),uuid4(),
      "smoke","SYNTHETIC",dict(dataset_version="fixture",
      selected=dict(algorithm="fixture",parameters={},validation={"count":1}),
      test={"count":1},seconds=0),{})
PY
dc --profile training restart mlflow
tracking_ready
dc --profile training run --rm --no-deps -T trainer python - <<'PY'
from mlflow import MlflowClient
import hashlib
from pathlib import Path
c=MlflowClient(tracking_uri="http://mlflow:5000")
e=c.get_experiment_by_name("inventra-synthetic-smoke")
r=c.search_runs([e.experiment_id])[0]
path=c.download_artifacts(r.info.run_id,"evaluation.json")
assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==r.data.tags["inventra.report_sha256"]
PY
docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}'
stack stop
