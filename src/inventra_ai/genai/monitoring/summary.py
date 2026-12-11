"""Bounded request telemetry and tenant-aware rate controls."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, insert, select

from inventra_ai.genai.contracts.types import Unavailable
from inventra_ai.genai.vectorstore import tables as t

R, U, ING, K = (
    table.c
    for table in (
        t.retrieval_runs,
        t.llm_usage_records,
        t.ingestion_runs,
        t.knowledge_bases,
    )
)


def throttle(session, config, actor, source, *, ingestion=False):
    key = f"genai:{actor}:{source}"
    if not session.scalar(
        select(func.pg_try_advisory_xact_lock(func.hashtextextended(key, 0)))
    ):
        raise Unavailable("Request rate limit exceeded for concurrent work")
    cutoff = datetime.now(UTC) - timedelta(minutes=1)
    if ingestion:
        query = (
            select(func.count())
            .select_from(t.ingestion_runs)
            .join(t.knowledge_bases, ING.knowledge_base_id == K.id)
            .where(
                K.owner_id == actor, K.source_type == source, ING.created_at >= cutoff
            )
        )
    else:
        query = (
            select(func.count())
            .select_from(t.retrieval_runs)
            .where(R.owner_id == actor, R.source_type == source, R.created_at >= cutoff)
        )
    if session.scalar(query) >= config.per_minute:
        raise Unavailable("Request rate limit exceeded")


def record(session, actor, source, mode, outcome, conversation_id=None):
    run_id = uuid4()
    session.execute(
        insert(t.retrieval_runs).values(
            id=run_id,
            owner_id=actor,
            source_type=source,
            mode=mode,
            conversation_id=conversation_id,
            result=outcome,
        )
    )
    return run_id


def summarize(session, actor, source):
    rows = session.execute(
        select(R.result, U.usage)
        .outerjoin(t.llm_usage_records, U.retrieval_id == R.id)
        .where(R.owner_id == actor, R.source_type == source)
        .order_by(R.created_at.desc(), R.id)
        .limit(500)
    ).all()
    results = [row.result for row in rows]
    usage = [row.usage for row in rows if row.usage is not None]
    ingestions = dict(
        session.execute(
            select(ING.status, func.count())
            .join(t.knowledge_bases, ING.knowledge_base_id == K.id)
            .where(K.owner_id == actor, K.source_type == source)
            .group_by(ING.status)
        ).all()
    )

    def total(key):
        values = [entry[key] for entry in usage if entry.get(key) is not None]
        return sum(values) if values else None

    def average(key):
        values = [entry[key] for entry in results if key in entry]
        return sum(values) / len(values) if values else None

    return {
        "sample_size": len(results),
        "sample_limit": 500,
        "provider_failures": sum(
            row.get("status") == "provider_unavailable" for row in results
        ),
        "retrieval_failures": sum(bool(row.get("retrieval_failed")) for row in results),
        "empty_retrieval": sum(row.get("documents") == 0 for row in results),
        "citation_failures": sum(
            row.get("status") == "citation_failed" for row in results
        ),
        "abstentions": sum(row.get("status") == "abstained" for row in results),
        "input_tokens": total("input_tokens"),
        "output_tokens": total("output_tokens"),
        "estimated_usd": total("estimated_usd"),
        "retrieval_ms": average("retrieval_ms"),
        "generation_ms": average("generation_ms"),
        "request_ms": average("request_ms"),
        "ingestion_status": ingestions,
        "last_completed_ingestion": session.scalar(
            select(func.max(ING.updated_at))
            .join(t.knowledge_bases, ING.knowledge_base_id == K.id)
            .where(
                K.owner_id == actor, K.source_type == source, ING.status == "COMPLETED"
            )
        ),
    }
