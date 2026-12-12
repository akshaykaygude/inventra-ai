"""Shared local entrypoint for PowerShell, POSIX and CI."""

import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / "deployment/private/demo.env"


def compose(*args):
    subprocess.run(["docker", "compose", "--env-file", str(ENV), *args], check=True)


def main(action):
    os.chdir(ROOT)
    keys = [
        line[:-1]
        for line in Path("deployment/config/demo.env.example").read_text().splitlines()
        if line.endswith("=") and not line.startswith("#")
    ]
    if action == "init":
        ENV.parent.mkdir(mode=0o700, exist_ok=True)
        with os.fdopen(
            os.open(ENV, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as file:
            for key in keys:
                print(key + "=" + secrets.token_urlsafe(48), file=file)
        return
    values = dict(
        line.split("=", 1)
        for line in ENV.read_text().splitlines()
        if line and not line.startswith("#")
    )
    if any(key in os.environ for key in keys):
        raise SystemExit("Remove conflicting shell secrets before using the demo")
    if len({values.get(key) for key in keys}) != len(keys) or any(
        not re.fullmatch("[A-Za-z0-9_-]{64}", values.get(key, ""))
        or len(set(values[key])) < 16
        for key in keys
    ):
        raise SystemExit("Missing, weak or reused demo secret")
    if action == "validate":
        compose("--profile", "*", "config", "--quiet")
    elif action == "build":
        compose("build", "api", "web")
    elif action == "up":
        compose("up", "-d", "--wait", "--wait-timeout", "300", "web")
    elif action == "migrate":
        compose("run", "--rm", "migrate")
    elif action == "health":
        for path in ("api/v1/health/ready", "dashboard", "inventory/transactions"):
            with urlopen("http://127.0.0.1:8080/" + path, timeout=10) as response:
                if response.status != 200:
                    raise RuntimeError("Health verification failed")
                body = response.read()
                if (b'"ready"' if path.startswith("api") else b'id="root"') not in body:
                    raise RuntimeError("Unexpected response")
        print("API ready and SPA reachable")
    elif action == "backup":
        subprocess.run([sys.executable, "deployment/scripts/backup.py"], check=True)
    elif action == "admin":
        compose("exec", "api", "python", "-m", "inventra_ai.cli.create_admin")
    elif action == "logs":
        compose("logs", "--tail", "80", "api", "web")
    elif action in ("status", "stop"):
        compose("--profile", "*", "ps" if action == "status" else "stop")
    else:
        raise SystemExit("Unknown operation")


if __name__ == "__main__":
    main(*sys.argv[1:])
