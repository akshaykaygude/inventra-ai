"""Manage local training, versioned prediction and monitoring."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.core.config import Settings
from inventra_ai.db.session import (
    DatabaseUnavailable,
    create_db_engine,
    create_session_factory,
)
from inventra_ai.ml.config import read_config
from inventra_ai.ml.contracts.datasets import CONTRACTS
from inventra_ai.ml.datasets.load import Unavailable, load_dataset
from inventra_ai.ml.registry.tables import model_versions, training_runs


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in (
        "validate",
        "baseline",
        "train",
        "tune",
        "evaluate",
        "compare",
        "models",
        "batch",
        "monitor",
    ):
        command = commands.add_parser(name)
        command.add_argument(
            "--source", required=True, choices=("OPERATIONAL", "SYNTHETIC")
        )
        if name in {"validate", "baseline", "train", "tune", "evaluate", "compare"}:
            command.add_argument("--family", choices=(*CONTRACTS, "all"), default="all")
        if name in {"validate", "baseline", "train", "tune"}:
            command.add_argument("--version")
        if name == "batch":
            command.add_argument("request", type=Path)
        if name == "monitor":
            command.add_argument("model_id", type=UUID)
    return cli


def execute(options, config, factory):
    name, source = options.command, options.source
    selected = getattr(options, "family", "all")
    families = tuple(CONTRACTS) if selected == "all" else (selected,)
    if name in {"train", "tune", "baseline"}:
        from inventra_ai.ml.services.training import execute as train

        if name == "tune" and config.trials == 0:
            raise Unavailable("Tuning requires a positive trial limit")
        result = {}
        for family in families:
            try:
                result[family] = train(
                    factory,
                    config,
                    family,
                    source,
                    options.version,
                    baselines_only=name == "baseline",
                )
            except Unavailable as error:
                result[family] = {"status": "NOT_TRAINABLE", "reason": str(error)}
        return result
    with factory.begin() as session:
        if name == "validate":
            return {
                family: load_dataset(
                    session, config, family, source, options.version
                ).registration["manifest"]
                for family in families
            }
        if name == "batch":
            from inventra_ai.ml.inference.service import BatchRequest, predict

            request = BatchRequest.model_validate_json(options.request.read_bytes())
            if request.source_type != source:
                raise Unavailable("CLI source and prediction request source differ")
            return predict(session, config, request)
        if name == "monitor":
            from inventra_ai.ml.monitoring.service import monitor

            return monitor(session, config, source, options.model_id)
        table = model_versions if name == "models" else training_runs
        query = select(table).where(
            table.c.source_type == source, table.c.family.in_(families)
        )
        rows = session.execute(
            query.order_by(table.c.created_at.desc()).limit(100)
        ).mappings()
        return [
            {key: value for key, value in row.items() if key != "configuration"}
            for row in rows
        ]


def main():
    options = parser().parse_args()
    try:
        config = read_config()
        engine = create_db_engine(Settings())
        try:
            result = execute(options, config, create_session_factory(engine))
        finally:
            engine.dispose()
    except Unavailable as error:
        print(json.dumps({"status": "unavailable", "reason": str(error)}))
        return 1
    except (
        DatabaseUnavailable,
        SQLAlchemyError,
        OSError,
        ValueError,
        ImportError,
    ) as error:
        print(json.dumps({"status": "failed", "reason": type(error).__name__}))
        return 1
    print(json.dumps(result, indent=2, default=str, allow_nan=False))
    return int(
        options.command in {"train", "tune", "baseline"}
        and all(
            item.get("status") in {"FAILED", "NOT_TRAINABLE"}
            for item in result.values()
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
