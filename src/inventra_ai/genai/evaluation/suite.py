"""Fixed deterministic evaluation with independently declared relevant documents."""

import json
from pathlib import Path
from statistics import mean
from time import perf_counter
from uuid import uuid4

from pydantic import Field
from sqlalchemy import insert

from inventra_ai.genai.contracts.types import Chat, Payload, Search, Unavailable
from inventra_ai.genai.rag.pipeline import answer
from inventra_ai.genai.retrieval.search import retrieve
from inventra_ai.genai.vectorstore import tables


class Case(Payload):
    question: str = Field(min_length=1, max_length=1000)
    relevant: list[str] = Field(default_factory=list, max_length=10)
    abstain: bool = False
    expected_excerpt: str | None = None


def read_cases(path: Path):
    with path.open("rb") as stream:
        raw = stream.read(100_001)
    if len(raw) > 100_000:
        raise Unavailable("Evaluation suite exceeds the file limit")
    values = json.loads(raw)
    if not isinstance(values, list) or not 1 <= len(values) <= 50:
        raise Unavailable("Evaluation suite requires between 1 and 50 cases")
    return [Case.model_validate(item) for item in values]


def score(titles, expected, k):
    relevant = set(expected)
    if not relevant:
        return None
    positions = {}
    for rank, item in enumerate(titles[:k], 1):
        if item in relevant:
            positions.setdefault(item, rank)
    return {
        "recall_at_k": len(positions) / len(relevant),
        "precision_at_k": len(positions) / k,
        "reciprocal_rank": 1 / min(positions.values()) if positions else 0.0,
    }


def evaluate(factory, config, actor, kb_id, cases, timezone):
    if config.provider != "demo" or config.embedding_provider != "demo":
        raise Unavailable(
            "Fixed evaluation uses only the deterministic demonstration providers"
        )
    retrieval, outcomes = {}, []
    source = "SYNTHETIC"
    retrieval_config = config.model_copy(update={"rerank": "none"})
    for mode in ("semantic", "keyword", "hybrid"):
        rows, times = [], []
        with factory() as session:
            for case in cases:
                hits, metrics = retrieve(
                    session,
                    retrieval_config,
                    actor,
                    Search(
                        source_type=source, knowledge_base_id=kb_id, query=case.question
                    ),
                    mode,
                )
                times.append(metrics["retrieval_ms"])
                result = score(
                    [hit.metadata["title"] for hit in hits], case.relevant, config.top_k
                )
                if result is not None:
                    rows.append(result)
        retrieval[mode] = {
            "evaluated_queries": len(rows),
            "mean_retrieval_ms": mean(times),
            **{
                key: mean(row[key] for row in rows) if rows else None
                for key in ("recall_at_k", "precision_at_k", "reciprocal_rank")
            },
        }
    for case in cases:
        started = perf_counter()
        with factory.begin() as session:
            response = answer(
                session,
                factory,
                config,
                actor,
                Chat(
                    source_type=source,
                    knowledge_base_id=kb_id,
                    question=case.question,
                ),
                timezone,
            )
        outcomes.append(
            {
                "question": case.question,
                "expected_abstention": case.abstain,
                "status": response["status"],
                "citations": len(response["citations"]),
                "numeric_excerpt_matches": (
                    any(
                        case.expected_excerpt in c["quotation"]
                        for c in response["citations"]
                    )
                    if case.expected_excerpt
                    else None
                ),
                "end_to_end_ms": (perf_counter() - started) * 1000,
            }
        )
    numeric = [
        row["numeric_excerpt_matches"]
        for row in outcomes
        if row["numeric_excerpt_matches"] is not None
    ]
    citations = sum(row["citations"] for row in outcomes)
    rejected = sum(row["status"] == "citation_failed" for row in outcomes)
    result = {
        "provider": "deterministic-extractive-v1",
        "cases": len(cases),
        "top_k": config.top_k,
        "retrieval": retrieval,
        "answer_results": outcomes,
        "citation_validation_pass_rate": (
            sum(row["status"] == "answered" for row in outcomes)
            / (sum(row["status"] == "answered" for row in outcomes) + rejected)
            if citations or rejected
            else None
        ),
        "accepted_citations": citations,
        "validation_rejections": rejected,
        "abstention_accuracy": mean(
            (row["status"] == "abstained") == row["expected_abstention"]
            for row in outcomes
        ),
        "numeric_excerpt_match_rate": mean(numeric) if numeric else None,
        "mean_end_to_end_ms": mean(row["end_to_end_ms"] for row in outcomes),
    }
    evaluation_id = uuid4()
    with factory.begin() as session:
        session.execute(
            insert(tables.rag_evaluation_runs).values(
                id=evaluation_id, owner_id=actor, source_type=source, result=result
            )
        )
    return result | {"id": str(evaluation_id)}
