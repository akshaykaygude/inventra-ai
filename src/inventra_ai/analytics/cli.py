"""Read an analytics report from the configured database."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.analytics.config import read_config
from inventra_ai.analytics.repositories.queries import AnalyticsRepository
from inventra_ai.analytics.schemas import Filters
from inventra_ai.analytics.services.reporting import run_report, wire
from inventra_ai.api.v1.analytics import REPORT_PATHS
from inventra_ai.core.config import Settings
from inventra_ai.db.session import (
    DatabaseUnavailable,
    create_db_engine,
    create_session_factory,
)
from inventra_ai.services.catalog import CatalogValidationError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", choices=REPORT_PATHS)
    parser.add_argument("--source", choices=["OPERATIONAL", "SYNTHETIC"], required=True)
    parser.add_argument("--from", dest="date_from", type=date.fromisoformat)
    parser.add_argument("--to", dest="date_to", type=date.fromisoformat)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    try:
        settings = Settings()
        config = read_config(settings.business_timezone, args.config)
        filters = Filters(
            source_type=args.source, date_from=args.date_from, date_to=args.date_to
        )
        engine = create_db_engine(settings)
        try:
            with create_session_factory(engine)() as session:
                repo = AnalyticsRepository(session, filters, config)
                result = {
                    "source_type": repo.source,
                    "date_from": repo.start,
                    "date_to": repo.end,
                    "freshness": repo.freshness,
                    "data": run_report(repo, args.report),
                }
                print(json.dumps(wire(result)))
        finally:
            engine.dispose()
    except CatalogValidationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (DatabaseUnavailable, SQLAlchemyError, OSError, ValueError):
        print("Analytics configuration or database unavailable", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
