# Inventra AI

AI-Powered Inventory Management & Expiry Intelligence System.

## Overview

Inventra AI is an intelligent inventory management platform designed for pharmaceutical and e-commerce industries.

## Implemented Backend

- Modular FastAPI application with a factory that accepts custom settings.
- Versioned health endpoint at `GET /api/v1/health`.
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
| `src/inventra_ai/api/v1/` | Versioned router and health endpoint |
| `src/inventra_ai/core/config.py` | Validated application settings |
| `tests/` | Package, health, and configuration tests |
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
| Swagger UI | <http://127.0.0.1:8000/docs> |
| ReDoc | <http://127.0.0.1:8000/redoc> |
| OpenAPI schema | <http://127.0.0.1:8000/openapi.json> |

The health endpoint returns HTTP 200 and `{"status": "healthy"}`.

## Lint and Test

```powershell
python -m ruff check .
python -m pytest -v
```

## Development Status

Under active development. The FastAPI backend foundation is in place.

## License

MIT License.
