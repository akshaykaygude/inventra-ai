FROM python:3.11-slim-trixie AS build
WORKDIR /build
COPY pyproject.toml README.md ./
COPY src src
RUN python -m venv /opt/app && /opt/app/bin/pip install --no-cache-dir --upgrade "setuptools>=82" && \
    /opt/app/bin/pip install --no-cache-dir torch==2.15.0+cpu --index-url https://download.pytorch.org/whl/cpu && \
    /opt/app/bin/pip install --no-cache-dir ".[ml,dl,genai,agents,automation,ml-training]" && /opt/app/bin/pip check

FROM python:3.11-slim-trixie
RUN apt-get update && apt-get upgrade -y --no-install-recommends && \
    apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* && \
    python -m pip install --upgrade --no-cache-dir "setuptools>=82" && \
    useradd -m -u 10001 app
COPY --from=build /opt/app /opt/app
ENV PATH="/opt/app/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY configs configs
COPY migrations migrations
COPY alembic.ini deployment/scripts/migrate.py ./
RUN mkdir -p data artifacts/models artifacts/experiments && chown -R app:app data artifacts
USER app
HEALTHCHECK --interval=15s --timeout=6s --start-period=60s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready',timeout=5)"
CMD ["python","-m","uvicorn","inventra_ai.main:app","--host","0.0.0.0","--port","8000","--no-access-log","--timeout-graceful-shutdown","25"]
