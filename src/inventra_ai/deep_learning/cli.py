"""Train and inspect source-scoped neural models from the terminal."""

import argparse
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.core.config import Settings
from inventra_ai.db.session import (
    DatabaseUnavailable,
    create_db_engine,
    create_session_factory,
)
from inventra_ai.deep_learning.config import read_config
from inventra_ai.ml.config import read_config as read_ml_config
from inventra_ai.ml.datasets.load import Unavailable, load_dataset
from inventra_ai.ml.registry.tables import model_versions, training_runs

ARCHITECTURES = {
    "demand": ("lstm", "gru", "cnn"),
    "expiry-risk": ("expiry-ann",),
    "supplier-delay": ("supplier-ann",),
    "anomaly": ("autoencoder",),
}


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in (
        "validate",
        "sequences",
        "train",
        "tune",
        "evaluate",
        "compare",
        "models",
        "monitor",
    ):
        command = commands.add_parser(name)
        command.add_argument(
            "--source", required=True, choices=("SYNTHETIC", "OPERATIONAL")
        )
        if name in {"train", "tune"}:
            command.add_argument(
                "--architecture",
                default="all",
                choices=("all", *(a for v in ARCHITECTURES.values() for a in v)),
            )
        if name in {"validate", "sequences", "train", "tune"}:
            command.add_argument("--version")
        if name == "monitor":
            command.add_argument("model_id", type=UUID)
    return cli


def execute(args, config, ml, factory):
    if args.command in {"train", "tune"}:
        from inventra_ai.deep_learning.training.experiment import execute as train

        result = {}
        for family, choices in ARCHITECTURES.items():
            if args.architecture != "all" and args.architecture not in choices:
                continue
            if args.architecture != "all":
                choices = (args.architecture,)
            try:
                result[family] = train(
                    factory, ml, config, family, choices, args.source, args.version
                )
            except Unavailable as error:
                result[family] = {"status": "NOT_TRAINABLE", "reason": str(error)}
        return result
    with factory.begin() as session:
        if args.command in {"validate", "sequences"}:
            from inventra_ai.deep_learning.evaluation.cohorts import cohorts

            output = {}
            names = ("demand",) if args.command == "sequences" else ARCHITECTURES
            for family in names:
                data = load_dataset(session, ml, family, args.source, args.version)
                try:
                    parts, history = cohorts(data, family, config)
                    output[family] = {
                        "version": data.registration["version"],
                        "rows": len(data.frame),
                        "eligible_split_counts": [len(part) for part in parts],
                        "sequence_count": len(history),
                    }
                except Unavailable as error:
                    output[family] = {"status": "NOT_TRAINABLE", "reason": str(error)}
            return output
        if args.command == "monitor":
            from inventra_ai.ml.monitoring.service import monitor

            return monitor(session, ml, args.source, args.model_id)
        table = model_versions if args.command == "models" else training_runs
        tag = table.c.contract if args.command == "models" else table.c.configuration
        query = select(table).where(
            table.c.source_type == args.source, tag["framework"].astext == "pytorch"
        )
        return [
            dict(row)
            for row in session.execute(
                query.order_by(table.c.created_at.desc()).limit(100)
            ).mappings()
        ]


def main():
    args = parser().parse_args()
    try:
        config, ml = read_config(), read_ml_config()
        if args.command == "tune" and not config.trials:
            raise Unavailable("Tuning requires a positive trial limit")
        engine = create_db_engine(Settings())
        try:
            report = execute(args, config, ml, create_session_factory(engine))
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
    print(json.dumps(report, indent=2, default=str, allow_nan=False))
    return int(
        args.command in {"train", "tune"}
        and all(value["status"] != "SUCCEEDED" for value in report.values())
    )


if __name__ == "__main__":
    raise SystemExit(main())
