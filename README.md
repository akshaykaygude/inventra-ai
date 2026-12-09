# Inventra AI

AI-Powered Inventory Management & Expiry Intelligence System.

## Overview

Inventra AI is an intelligent inventory management platform designed for pharmaceutical and e-commerce industries.

## Implemented Backend

- Modular FastAPI application with a factory that accepts custom settings.
- Versioned health endpoint at `GET /api/v1/health`.
- PostgreSQL readiness endpoint at `GET /api/v1/health/ready`.
- Synchronous SQLAlchemy sessions and an Alembic baseline for future models.
- Validated application settings from environment variables and a local `.env` file.
- Swagger UI, ReDoc, and an OpenAPI schema.
- Automated tests for application startup, settings, and the health response.

## Planned Features

- Inventory and stock management
- Batch and expiry tracking
- Demand forecasting
- Expiry risk prediction
- Deep learning
- Generative AI
- RAG-based assistant
- Agentic AI
- Intelligent automation

## Planned Technology Stack

Python, FastAPI, PostgreSQL, Scikit-learn, PyTorch, LangChain, LangGraph, OpenAI, Docker and GitHub Actions.

## Project Structure

| Path | Description |
|---|---|
| `src/inventra_ai/main.py` | FastAPI application factory and Uvicorn entry point |
| `src/inventra_ai/api/v1/` | Versioned router, liveness, and readiness |
| `src/inventra_ai/core/config.py` | Validated application settings |
| `src/inventra_ai/db/` | SQLAlchemy base, engine, and sessions |
| `alembic.ini`, `migrations/` | Alembic configuration and baseline revision |
| `tests/` | Unit tests and PostgreSQL integration tests |
| `docs/` | Project documentation |
| `configs/` | Project configuration directory |
| `.env.example` | Sample local environment configuration |
| `pyproject.toml` | Dependencies, build metadata, and Ruff configuration |
| `.github/workflows/ci.yml` | GitHub Actions quality checks |

## Local Development on Windows

From the repository root, use Python 3.11 to create a virtual environment
and install the backend and development dependencies.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Create a local configuration file if you need to change the defaults. Skip
the copy if you already have a `.env` file.

```powershell
Copy-Item .env.example .env
```

Edit `.env` in the repository root. Git ignores this file. PowerShell
environment variables override values in `.env`. For example, set
`$env:INVENTRA_DEBUG = 'true'` to enable debug mode for commands started from
that PowerShell session.

| Variable | Default |
|---|---|
| `INVENTRA_APP_NAME` | `Inventra AI` |
| `INVENTRA_APP_VERSION` | `0.1.0` |
| `INVENTRA_ENVIRONMENT` | `development` (also accepts `testing` or `production`) |
| `INVENTRA_DEBUG` | `false` |
| `INVENTRA_API_V1_PREFIX` | `/api/v1` |

Start Uvicorn from the repository root so the application can load `.env`.

```powershell
python -m uvicorn inventra_ai.main:app --host 127.0.0.1 --port 8000
```

| Endpoint | Default URL |
|---|---|
| Health | <http://127.0.0.1:8000/api/v1/health> |
| Database readiness | <http://127.0.0.1:8000/api/v1/health/ready> |
| Swagger UI | <http://127.0.0.1:8000/docs> |
| ReDoc | <http://127.0.0.1:8000/redoc> |
| OpenAPI schema | <http://127.0.0.1:8000/openapi.json> |

Liveness returns HTTP 200 and `{"status": "healthy"}` with or without a
database. Readiness runs `SELECT 1`. It returns HTTP 200 with
`{"status": "ready", "database": "connected"}` on success and HTTP 503 with
`{"status": "not_ready", "database": "unavailable"}` if the database is
unconfigured or unreachable.

## PostgreSQL Setup on Windows

Use an installed PostgreSQL server and its `psql.exe` client. CI uses
PostgreSQL 16. From PowerShell, run the client against your local instance,
adjusting the executable path and port for your installation.

```powershell
& 'C:\Program Files\PostgreSQL\16\bin\psql.exe' -h 127.0.0.1 -p 5432 -U postgres -d postgres
```

As a local administrator, run these commands if the dedicated roles and
databases do not already exist. The `\password` commands prompt interactively.

```sql
CREATE ROLE inventra_dev LOGIN;
\password inventra_dev
CREATE ROLE inventra_test LOGIN;
\password inventra_test
CREATE DATABASE inventra_ai OWNER inventra_dev;
CREATE DATABASE inventra_ai_test OWNER inventra_test;
```

Set `INVENTRA_DATABASE_URL` in your ignored `.env` using this URL format.
Replace the placeholder with your local password and percent-encode any
reserved URL characters in the username or password.

```dotenv
INVENTRA_DATABASE_URL=postgresql+psycopg://inventra_dev:REPLACE_ME@127.0.0.1:5432/inventra_ai
```

| Variable | Default |
|---|---|
| `INVENTRA_DATABASE_URL` | Unset |
| `INVENTRA_DATABASE_POOL_SIZE` | `5` persistent connections |
| `INVENTRA_DATABASE_MAX_OVERFLOW` | `5` extra connections |
| `INVENTRA_DATABASE_POOL_TIMEOUT` | `5` seconds to wait for a pooled connection |
| `INVENTRA_DATABASE_CONNECT_TIMEOUT` | `3` seconds for libpq to connect |

The app lifespan owns the synchronous engine and disposes it at shutdown.
The engine connects on demand and checks pooled connections before reuse.
Use `Depends(get_db)` in synchronous database-backed endpoints to receive
a request-scoped SQLAlchemy session. Write operations should commit
explicitly. The dependency rolls back on exceptions and closes the session
after use.

Run Alembic from the repository root with the development database URL set.
The initial revision records the baseline without creating business tables.

```powershell
python -m alembic upgrade head
python -m alembic current
python -m alembic history
```

## Lint and Test

```powershell
python -m ruff check .
python -m pytest -v
python -m pip check
```

For real PostgreSQL tests, use the dedicated disposable `inventra_ai_test`
database. Set the test URL in PowerShell using the same URL format and the
test role's own credentials. Keep this URL out of committed files.

```powershell
$env:INVENTRA_TEST_DATABASE_URL = Read-Host 'Dedicated PostgreSQL test URL'
$env:INVENTRA_REQUIRE_POSTGRESQL = '1'
python -m pytest -v -m postgresql
```

The integration suite checks connectivity, readiness, and the Alembic
upgrade, downgrade, and re-upgrade. CI requires all integration tests
against its disposable PostgreSQL 16 service. Locally, the integration tests
are skipped if the test URL is absent and the requirement flag is unset.
Starlette currently emits a deprecation warning for the HTTPX-backed
TestClient. HTTPX is retained for compatibility with the supported versions.

## Development Status

Under active development. The FastAPI backend foundation is in place.

## License

MIT License.
