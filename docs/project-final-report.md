# DEV-026 implementation and evidence
See [issue #42](https://github.com/akshaykaygude/inventra-ai/issues/42) for
the live acceptance record and linked PR checks. This report distinguishes
implementation evidence from optional runtime sign-off.

| Patches | Evidence | Scope |
| --- | --- | --- |
| P501–502 | Issue and feature branch | Protected main workflow |
| P503–505 | Requirements, audit and private directories | Native and demo separation |
| P506–510 | Dockerfiles, allowlist and Compose | Standalone Compose validation, runtime checked by CI |
| P511–512 | Source-scoped tracking and report digest | Local SQLite run and artifact verified |
| P513–515 | DVC lock and pipeline commands | Fictional generation reproduced twice |
| P516–519 | Registry, preflight, model and rollback guides | Trusted artifacts, explicit Admin transitions |
| P520 | Monitoring review reasons | Synthetic unit tests, no scheduled training |
| P521–523 | Health, metrics and scrape configuration | Local API and database probes |
| P524–526 | Six dashboards, structured events and seven rules | Static checks, live alert drills in #43 |
| P527–528 | Private initializer and reverse proxy | No TLS termination in demo |
| P529–533 | Backups, restoration, stack CLI, bootstrap and migration owner | Disposable PostgreSQL drills |
| P534 | Private workflow profile | No n8n executions, #37 |
| P535 | Browser regression and registry tests | Provider and model UI coverage in #41 |
| P536–537 | Trivy, SBOM and protected quality job | Inspect CI evidence per SHA |
| P538–539 | Manual workflows | Disabled by default, no publication or deployment |
| P540 | Native browser and recovery checks, isolated container job | Remaining cross-profile drills in #43 |
| P541–542 | Reference hosting and runbooks | No cloud resources |
| P543–545 | Local audit and protected PR workflow | Verify PR and main run conclusions on GitHub |

## Workspace observations
Windows, Python 3.11.9, Node 24.12.0, npm 11.6.2, Git 2.56.0.windows.3,
GitHub CLI 2.106.1, PostgreSQL 16.15 and vector 0.8.6. Eight logical processors,
16 GiB installed memory and approximately 454 GB free on E at inspection.
No local Docker CLI, engine pipe or n8n. WSL executable was present without
verified WSL2 availability. Workspace tools included Compose 5.8.1,
DVC 3.67.1 and Trivy 0.77.0. The native host passed the frontend lint, typecheck,
seven unit tests, build and seven Edge journeys. The Python suite passed 297
tests with required PostgreSQL. Always check current head CI after changes.

DVC generated 2,144 fictional rows with SHA-256
555f2e753fa099bdbe99c38039d6c4f3d1440b98a2a41e34217b1812e78df331.
MLflow Skinny 3.18.1 logged a fictional tracking smoke run and evaluation.json.
No model accuracy claim follows. Migration advanced from empty to 20261212_0013,
downgraded to 20261211_0012 and upgraded again. A populated local restore
took 6.53 seconds including verification. Recovered one Admin and a fictional
category, authenticated, checked a 401 and parsed metrics. No RTO or RPO guarantee.

Trivy found no high or critical Dockerfile misconfigurations with embedded checks
or high/critical production npm findings in the local lock scan. Local setuptools
78.1.0 was patched to 78.1.1 for CVE-2025-47273. The installed Python package
rescan returned zero high/critical findings. Image results can differ. Inspect
the job report and [limitations](project-limitations.md) before release.

## Linux container evidence
[PR run 48979093061](https://github.com/akshaykaygude/inventra-ai/actions/runs/48979093061)
verified both builds, migration, seven additional Chromium journeys against
production assets, PostgreSQL restore and restart, seven promtool rules,
six provisioned dashboards, a live database sample and MLflow report digest
after restart. Startup took 30 seconds on that runner. A resource snapshot found
1.833 GiB for MLflow near its previous 2 GiB ceiling. The demo now permits 3 GiB.
Trivy found 87 Debian, four Python and 33 Alpine high/critical findings on
that earlier build. The follow-up image revision updates Debian, Alpine packages
and both copies of setuptools. Consult the latest SBOM and scan, including
distribution findings with no published fix, before any release. #43 tracks
remaining security review. Passing CI does not authorize publication.

## Operator references
* [Deployment](deployment-architecture.md), [setup](docker-setup-guide.md),
  [security](deployment-security-guide.md), [cloud](cloud-deployment-guide.md)
* [MLOps](mlops-architecture.md), [DVC](dvc-guide.md), [MLflow](mlflow-guide.md),
  [model review](model-deployment-guide.md), [rollback](model-rollback-guide.md)
* [Monitoring](monitoring-guide.md), [Grafana](prometheus-grafana-guide.md),
  [restore](backup-restore-guide.md), [releases](deployment-runbook.md)
