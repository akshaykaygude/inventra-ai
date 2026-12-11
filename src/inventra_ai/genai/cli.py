"""Manage authorized GenAI records and deterministic evaluation locally."""

import argparse
import json
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import insert, select
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.core.config import Settings
from inventra_ai.db.session import (
    DatabaseUnavailable,
    create_db_engine,
    create_session_factory,
)
from inventra_ai.genai.chunking.split import chunks
from inventra_ai.genai.config import settings
from inventra_ai.genai.contracts.types import Chat, Named, Search, Unavailable
from inventra_ai.genai.documents.parsing import parse
from inventra_ai.genai.evaluation.suite import evaluate, read_cases
from inventra_ai.genai.monitoring.summary import summarize
from inventra_ai.genai.providers.adapters import health
from inventra_ai.genai.rag.pipeline import answer
from inventra_ai.genai.retrieval.search import retrieve
from inventra_ai.genai.services.knowledge import ingest, reindex
from inventra_ai.genai.vectorstore.tables import knowledge_bases
from inventra_ai.models import Admin
from inventra_ai.services.catalog import CatalogNotFound


def arguments():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("providers")
    parse_file = commands.add_parser("parse")
    parse_file.add_argument("file", type=Path)
    for name in (
        "create-kb",
        "ingest",
        "index",
        "reindex",
        "semantic",
        "keyword",
        "hybrid",
        "ask",
        "evaluate",
        "monitor",
    ):
        command = commands.add_parser(name)
        command.add_argument("--actor", type=UUID, required=True)
        command.add_argument(
            "--source", choices=("OPERATIONAL", "SYNTHETIC"), required=True
        )
        if name in {"ingest", "semantic", "keyword", "hybrid", "evaluate"}:
            command.add_argument("--kb", type=UUID, required=True)
        if name in {"parse", "ingest", "evaluate", "ask"}:
            command.add_argument("file", type=Path)
        if name in {"semantic", "keyword", "hybrid"}:
            command.add_argument("query")
        if name in {"index", "reindex"}:
            command.add_argument("document", type=UUID)
        if name == "create-kb":
            command.add_argument("name")
    return cli.parse_args()


def bounded_read(file, limit):
    with file.open("rb") as stream:
        content = stream.read(limit + 1)
    if len(content) > limit:
        raise Unavailable("File exceeds configured limit")
    return content


def execute(args, factory, config, timezone):
    with factory() as session:
        if not session.scalar(
            select(Admin.id).where(Admin.id == args.actor, Admin.is_active)
        ):
            raise Unavailable("Actor is not an active Admin")
    if args.command == "evaluate":
        if args.source != "SYNTHETIC":
            raise Unavailable("Fixed evaluation requires synthetic source")
        return evaluate(
            factory, config, args.actor, args.kb, read_cases(args.file), timezone
        )
    with factory.begin() as session:
        match args.command:
            case "create-kb":
                return dict(
                    session.execute(
                        insert(knowledge_bases)
                        .values(
                            id=uuid4(),
                            owner_id=args.actor,
                            source_type=args.source,
                            name=Named(name=args.name).name,
                        )
                        .returning(knowledge_bases)
                    )
                    .mappings()
                    .one()
                )
            case "ingest":
                return ingest(
                    session,
                    config,
                    args.actor,
                    args.source,
                    args.kb,
                    bounded_read(args.file, config.max_document_bytes),
                    args.file.name,
                )
            case "index" | "reindex":
                return reindex(session, config, args.actor, args.source, args.document)
            case "semantic" | "keyword" | "hybrid":
                rows, stats = retrieve(
                    session,
                    config,
                    args.actor,
                    Search(
                        knowledge_base_id=args.kb,
                        source_type=args.source,
                        query=args.query,
                    ),
                    args.command,
                )
                return {
                    "items": [row.model_dump(mode="json") for row in rows],
                    "metrics": stats,
                }
            case "ask":
                chat = Chat.model_validate_json(bounded_read(args.file, 20_000))
                if chat.source_type != args.source:
                    raise Unavailable("CLI source and request source differ")
                return answer(session, factory, config, args.actor, chat, timezone)
            case _:
                return summarize(session, args.actor, args.source)


def main():
    args = arguments()
    try:
        config = settings()
        if args.command == "providers":
            result = health(config)
        elif args.command == "parse":
            title, fmt, blocks = parse(
                bounded_read(args.file, config.max_document_bytes),
                args.file.name,
                config,
            )
            result = {
                "title": title,
                "format": fmt,
                "blocks": len(blocks),
                "chunks": len(chunks(blocks, config)),
            }
        else:
            app = Settings()
            engine = create_db_engine(app)
            try:
                result = execute(
                    args, create_session_factory(engine), config, app.business_timezone
                )
            finally:
                engine.dispose()
    except (Unavailable, CatalogNotFound) as error:
        print(json.dumps({"status": "unavailable", "reason": str(error)}))
        return 1
    except (
        DatabaseUnavailable,
        SQLAlchemyError,
        ImportError,
        OSError,
        ValueError,
    ) as error:
        print(json.dumps({"status": "failed", "reason": type(error).__name__}))
        return 1
    print(json.dumps(result, indent=2, default=str, allow_nan=False))
    return int(result.get("status") == "FAILED")


if __name__ == "__main__":
    raise SystemExit(main())
