# Docker setup
Use Linux containers, a running Docker Engine, current Compose with profiles,
Python 3.11 and sufficient disk for the CPU training image and build layers.
Run from the repository root in an isolated project. Check docker info first.
The following creates a new private environment and refuses to overwrite it.

```sh
python deployment/scripts/stack.py init
python deployment/scripts/stack.py validate
python deployment/scripts/stack.py build
python deployment/scripts/stack.py up
python deployment/scripts/stack.py health
python deployment/scripts/stack.py admin
```

Open http://127.0.0.1:8080/login only after readiness. The interactive CLI creates
the first Admin and refuses reinitialization. Choose a fresh randomly generated
password. The stack checks the JWT signing key at migration time. Verify login and
refresh a protected route. In-memory login expires on refresh by design.
Use the same actions through PowerShell `./deployment/scripts/stack.ps1 status`
or `sh deployment/scripts/stack.sh status`. Run logs for recent API/web events
and stop for graceful shutdown. Preserve the generated environment and volumes.
Before updating existing data follow the [runbook](deployment-runbook.md).

For native development follow [frontend setup](frontend-setup-guide.md), using the
existing Python environment, PostgreSQL and untracked settings. Native ports
are 5173 and 8000. Container and native accounts are independent.
