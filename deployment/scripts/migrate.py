"""Single migration owner. Reject concurrent jobs and check the actual head."""

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

from inventra_ai.core.config import Settings
from inventra_ai.core.security import require_signing_key
from inventra_ai.db.session import create_db_engine


def main():
    settings = Settings()
    require_signing_key(settings)
    config = Config("alembic.ini")
    target = ScriptDirectory.from_config(config).get_current_head()
    with create_db_engine(settings).connect() as db:
        if not db.scalar(text("select pg_try_advisory_lock(260533)")):
            raise RuntimeError("Another migration owns this database")
        context = MigrationContext.configure(db)
        print("Revision", context.get_current_revision(), "target", target)
        db.commit()
        command.upgrade(config, "head")
        if context.get_current_revision() != target or not db.scalar(
            text("select extversion from pg_extension where extname='vector'")
        ):
            raise RuntimeError("Schema verification failed")
        print("Verified", target)


if __name__ == "__main__":
    main()
