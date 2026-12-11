"""Local agent inspection and synchronous workflow execution."""

import argparse
import json
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select

from inventra_ai.agentic_ai.agents.catalog import SPECIALISTS
from inventra_ai.agentic_ai.config import settings
from inventra_ai.agentic_ai.contracts.types import RunRequest
from inventra_ai.agentic_ai.evaluation.suite import evaluate
from inventra_ai.agentic_ai.planning.supervisor import ROUTES
from inventra_ai.agentic_ai.services import runs
from inventra_ai.agentic_ai.state import tables as t
from inventra_ai.core.config import get_settings
from inventra_ai.db.session import create_db_engine, create_session_factory
from inventra_ai.models import Admin


def database_command(args, config):
    app = get_settings()
    engine = create_db_engine(app)
    factory = create_session_factory(engine)
    try:
        with factory() as session:
            admin = session.get(Admin, args.admin)
            if not admin or not admin.is_active:
                raise ValueError("Active Admin required")
        if args.command == "run":
            payload = RunRequest.model_validate_json(args.payload.read_text("utf-8"))
            if payload.source_type != args.source:
                raise ValueError("Payload source must match explicit CLI source")
            row, _ = runs.reserve(
                factory,
                args.admin,
                payload,
                args.key or str(uuid4()),
                config,
            )
            run_id = row["id"]
        elif args.command == "prune-checkpoints":
            return {
                "threads_pruned": runs.prune_checkpoints(
                    factory,
                    engine,
                    args.admin,
                    args.source,
                    config,
                )
            }
        elif args.command == "persist-evaluation":
            if args.source != "SYNTHETIC":
                raise ValueError("Fictional evaluations require SYNTHETIC source")
            result = evaluate()
            identifier = uuid4()
            with factory.begin() as session:
                session.execute(
                    t.evaluations.insert().values(
                        id=identifier,
                        owner_id=args.admin,
                        source_type=args.source,
                        mode=result["mode"],
                        scenarios=result["scenarios"],
                        metrics={k: v for k, v in result.items() if k != "scenarios"},
                        updated_at=func.now(),
                    )
                )
            return {"evaluation_id": identifier, **result}
        elif args.command == "monitoring":
            r = t.runs.c
            with factory() as session:
                return dict(
                    session.execute(
                        select(r.status, func.count())
                        .where(r.owner_id == args.admin, r.source_type == args.source)
                        .group_by(r.status)
                    )
                    .tuples()
                    .all()
                )
        else:
            run_id = args.run_id
        if args.command in {"run", "resume"}:
            row = runs.run_graph(
                factory,
                engine,
                args.admin,
                args.source,
                run_id,
                config,
                app.business_timezone,
            )
        else:
            with factory() as session:
                row = runs.owned_run(session, args.admin, args.source, run_id)
                table = {
                    "tasks": t.tasks,
                    "tool-calls": t.tool_calls,
                    "recommendations": t.recommendations,
                }.get(args.command)
                if table is not None:
                    query = select(table).where(table.c.run_id == run_id).limit(200)
                    return [dict(row) for row in session.execute(query).mappings()]
        return {
            k: v
            for k, v in row.items()
            if k not in {"request_payload", "request_hash", "request_key"}
        }
    finally:
        engine.dispose()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in (
        "validate-config",
        "agents",
        "tools",
        "workflows",
        "evaluate",
        "graph",
    ):
        commands.add_parser(name)
    for name in (
        "run",
        "inspect",
        "tasks",
        "tool-calls",
        "resume",
        "recommendations",
        "monitoring",
        "prune-checkpoints",
        "persist-evaluation",
    ):
        command = commands.add_parser(name)
        command.add_argument("--admin", type=UUID, required=True)
        command.add_argument(
            "--source", required=True, choices=("OPERATIONAL", "SYNTHETIC")
        )
        if name == "run":
            command.add_argument("payload", type=Path)
            command.add_argument("--key")
        elif name not in {"monitoring", "prune-checkpoints", "persist-evaluation"}:
            command.add_argument("run_id", type=UUID)
    args = parser.parse_args(argv)
    config = settings()
    if args.command == "validate-config":
        result = config.model_dump(mode="json")
    elif args.command == "agents":
        result = {name: spec.description for name, spec in SPECIALISTS.items()}
    elif args.command == "tools":
        from inventra_ai.agentic_ai.tools.registry import manifest

        result = manifest(config)
    elif args.command == "workflows":
        result = ROUTES
    elif args.command == "evaluate":
        result = evaluate()
    elif args.command == "graph":
        from inventra_ai.agentic_ai.graphs.review import build

        print(build().get_graph().draw_mermaid())
        return
    else:
        result = database_command(args, config)
    print(json.dumps(jsonable_encoder(result), indent=2))


if __name__ == "__main__":
    main()
