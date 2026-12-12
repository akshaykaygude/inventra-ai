"""Custom archives. Restore only to a freshly created disposable database."""

import argparse
import hashlib
import os
import secrets
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--restore", type=Path)
    parser.add_argument("--retain-days", type=int)
    args = parser.parse_args()
    os.umask(0o077)
    prefix = (
        []
        if args.local
        else [
            "docker",
            "compose",
            "--env-file",
            "deployment/private/demo.env",
            "exec",
            "-T",
            "db",
        ]
    )

    def run(cmd, *options, **kwargs):
        user = [] if args.local or cmd == "pg_restore_list" else ["-U", "postgres"]
        if cmd == "pg_restore_list":
            cmd = "pg_restore"
        subprocess.run([*prefix, cmd, *user, *options], check=True, **kwargs)

    root = Path("backups")
    root.mkdir(mode=0o700, exist_ok=True)
    now = datetime.now(UTC)
    path = args.restore or root / now.strftime("inventra-%Y%m%dT%H%M%S%fZ.dump")
    checksum = path.with_suffix(".sha256")
    if not args.restore:
        with path.open("xb") as output:
            run(
                "pg_dump",
                "-Fc",
                "-d",
                os.environ["PGDATABASE"] if args.local else "inventra",
                stdout=output,
            )
        checksum.write_text(digest(path))
    if checksum.read_text().strip() != digest(path):
        raise ValueError("Archive checksum mismatch")
    with path.open("rb") as stream:
        run("pg_restore_list", "--list", stdin=stream, stdout=subprocess.DEVNULL)
    print("Verified", path)
    if args.restore:
        db = "inventra_restore_" + secrets.token_hex(6)
        run("createdb", "-T", "template0", db)
        print("Disposable target", db, flush=True)
        with path.open("rb") as stream:
            run(
                "pg_restore",
                "--exit-on-error",
                "--single-transaction",
                "-d",
                db,
                stdin=stream,
            )
        run(
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            db,
            "-c",
            "SELECT version_num FROM alembic_version;"
            "SELECT extversion FROM pg_extension WHERE extname='vector';"
            "SELECT count(*) FROM admins; SELECT count(*) FROM products;",
        )
    elif args.retain_days is not None:
        if args.retain_days < 1:
            raise ValueError("Positive retention required")
        for old in root.glob("inventra-????????T????????????Z.dump"):
            side = old.with_suffix(".sha256")
            if (
                old.stat().st_mtime
                < (now - timedelta(days=args.retain_days)).timestamp()
                and side.is_file()
                and side.read_text().strip() == digest(old)
            ):
                old.unlink()
                side.unlink()


if __name__ == "__main__":
    main()
