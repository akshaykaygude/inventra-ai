"""Run analytical jobs outside the API process."""

import argparse
import json
import logging
import os
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from inventra_ai.core.config import Settings
from inventra_ai.data_engineering.config import read_config
from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.data_engineering.datasets.artifacts import (
    json_value,
    safe_path,
    verify_bundle,
)
from inventra_ai.data_engineering.monitoring import queries
from inventra_ai.data_engineering.pipelines.run import PipelineBusy, PipelineFailed, run
from inventra_ai.data_engineering.synthetic.generator import FIXTURE, Profile, generate
from inventra_ai.db.session import create_db_engine, create_session_factory
from inventra_ai.schemas.product_batch import BatchPage


def _arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("full", "incremental", "build-datasets", "synthetic"):
        sub = commands.add_parser(command)
        if command != "synthetic":
            sub.add_argument(
                "--source", choices=["operational", "synthetic"], required=True
            )
        sub.add_argument("--profile", choices=["demo", "fixture"], default="demo")
        for name in (
            "products",
            "categories",
            "suppliers",
            "warehouses",
            "customers",
            "days",
            "seed",
            "lead_time_days",
            "shelf_life_days",
        ):
            sub.add_argument("--" + name.replace("_", "-"), type=int)
        sub.add_argument("--demand-scale", type=float)
        sub.add_argument("--start", type=date.fromisoformat)
    check = commands.add_parser("quality")
    check.add_argument("--source", choices=["operational", "synthetic"], required=True)
    check.add_argument("--bundle", required=True)
    commands.add_parser("status")
    commands.add_parser("datasets")
    return parser.parse_args()


def _engine(variable):
    value = os.environ.get(variable)
    if not value:
        raise ValueError(f"Set {variable} explicitly")
    return create_db_engine(Settings(database_url=value))


def _profile(args):
    base = FIXTURE if args.profile == "fixture" else Profile()
    return Profile(
        **{
            name: getattr(args, name, None)
            if getattr(args, name, None) is not None
            else getattr(base, name)
            for name in Profile.__dataclass_fields__
        }
    )


def _write_synthetic(sim, config):
    home = safe_path(config.artifact_root, "raw", "synthetic")
    home.mkdir(parents=True, exist_ok=True)
    target = safe_path(home, "synthetic-source.json")
    name = None
    try:
        with NamedTemporaryFile(
            "w", encoding="utf-8", dir=home, delete=False
        ) as stream:
            name = Path(stream.name)
            json.dump(
                {
                    "source_type": "SYNTHETIC",
                    "provenance": sim.provenance,
                    "records": sim.records,
                    "fictional_customer_ids": sim.customer_ids,
                    "injected_anomaly_movement_ids": sorted(sim.anomalies),
                    "fictional_order_customer_links": {
                        str(key): value for key, value in sim.sales_customers.items()
                    },
                },
                stream,
                default=json_value,
                sort_keys=True,
            )
        name.replace(target)
    finally:
        if name is not None:
            name.unlink(missing_ok=True)
    return {
        "source_type": "SYNTHETIC",
        "row_count": sim.count,
        "provenance": sim.provenance,
    }


def _execute(args, config):
    if args.command == "synthetic":
        return _write_synthetic(generate(_profile(args), config.max_rows), config)
    if args.command == "quality":
        path = safe_path(config.artifact_root, "features", args.source, args.bundle)
        return {"datasets": verify_bundle(path)}
    engine = _engine("INVENTRA_ANALYTICS_DATABASE_URL")
    source_engine = None
    try:
        if args.command in {"status", "datasets"}:
            with create_session_factory(engine)() as session:
                return (
                    queries.summary(session)
                    if args.command == "status"
                    else queries.page(
                        session, a.dataset_versions, BatchPage(), order="created_at"
                    )
                )
        source_type = args.source.upper()
        profile = _profile(args) if source_type == "SYNTHETIC" else None
        if source_type == "OPERATIONAL":
            source_engine = _engine("INVENTRA_SOURCE_DATABASE_URL")
        return run(
            engine,
            config,
            source_type,
            source_engine=source_engine,
            profile=profile,
            incremental=args.command == "incremental",
            timezone_name=Settings().business_timezone,
        )
    finally:
        engine.dispose()
        if source_engine is not None:
            source_engine.dispose()


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = _arguments()
    try:
        result = _execute(args, read_config(args.config))
    except (PipelineFailed, PipelineBusy) as error:
        logging.error(json.dumps({"event": "command_failed", "reason": str(error)}))
        return 1
    except Exception:
        logging.error(
            json.dumps(
                {"event": "command_failed", "reason": "CONFIGURATION_OR_ARTIFACT_ERROR"}
            )
        )
        return 1
    print(json.dumps(result, default=json_value, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
