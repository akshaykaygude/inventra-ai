"""Local disposable drill. Requires a new empty inventra_release_026."""

import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
from sqlalchemy import select
from sqlalchemy.engine import make_url

from inventra_ai.core.config import Settings
from inventra_ai.main import create_app
from inventra_ai.models.category import Category
from inventra_ai.services.auth import initialize_admin


def main():
    url = make_url(os.environ["INVENTRA_DATABASE_URL"])
    if (
        url.database != "inventra_release_026"
        or url.host != "127.0.0.1"
        or os.getenv("PGDATABASE") != url.database
        or os.getenv("PGHOST") != url.host
        or os.getenv("PGPORT") != str(url.port)
    ):
        raise ValueError("Use a matching disposable local database")
    os.environ["INVENTRA_METRICS"] = "1"
    email = "recovery@example.com"
    password = secrets.token_urlsafe(36)
    with TestClient(create_app(Settings())) as client:
        with client.app.state.db_session_factory() as session:
            initialize_admin(session, email, "Recovery Test", password)
            session.add(Category(name="Fictional"))
            session.commit()
    backup = [sys.executable, "deployment/scripts/backup.py", "--local"]
    output = subprocess.check_output(backup, text=True)
    path = Path(output.strip().removeprefix("Verified "))
    start = time.monotonic()
    out = subprocess.check_output([*backup, "--restore", str(path)], text=True)
    print(out, time.monotonic() - start)
    db = re.search("inventra_restore_[a-f0-9]+", out)[0]
    settings = Settings(
        database_url=url.set(database=db).render_as_string(hide_password=False)
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/auth/me").status_code == 401
        token = client.post(
            "/api/v1/auth/login", data=dict(username=email, password=password)
        ).json()["access_token"]
        assert (
            client.get(
                "/api/v1/auth/me", headers={"Authorization": "Bearer " + token}
            ).json()["email"]
            == email
        )
        with client.app.state.db_session_factory() as session:
            assert session.scalar(select(Category.name)) == "Fictional"
        response = client.get("/metrics")
        print([m.name for m in text_string_to_metric_families(response.text)])
        assert (
            response.status_code == 200 and "inventra_database_up 1.0" in response.text
        )


if __name__ == "__main__":
    main()
