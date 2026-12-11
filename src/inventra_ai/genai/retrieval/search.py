"""Exact pgvector ranking, PostgreSQL text search and bounded rank fusion."""

import re
from functools import lru_cache
from time import perf_counter

from sqlalchemy import case, func, literal_column, or_, select

from inventra_ai.genai.contracts.types import Evidence
from inventra_ai.genai.embeddings.vectors import embed, embedding_space
from inventra_ai.genai.providers.adapters import (
    local_path,
    terms,
)
from inventra_ai.genai.services.knowledge import C, D, V, owned_kb
from inventra_ai.genai.vectorstore import tables as t

STOP = frozenset(
    "a an and are can do for how in is of on our the to what when which with".split()
)
IDENTIFIER = re.compile(r"\b[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)+\b")


def scope(request):
    active = (
        select(func.max(V.version))
        .where(V.document_id == D.id)
        .correlate(t.documents)
        .scalar_subquery()
    )
    query = (
        select(
            C.id,
            C.body,
            C.page,
            C.section,
            C.position,
            V.id.label("version_id"),
            V.version,
            V.created_at,
            D.id.label("document_id"),
            D.title,
        )
        .join(t.document_versions, C.version_id == V.id)
        .join(t.documents, V.document_id == D.id)
        .where(
            D.knowledge_base_id == request.knowledge_base_id,
            D.archived_at.is_(None),
            V.version == active,
        )
    )
    if request.document_id:
        query = query.where(D.id == request.document_id)
    return query


def semantic(session, config, request, query):
    (vector,) = embed(config, request.source_type, [request.query])
    space, _ = embedding_space(config)
    E = t.chunk_embeddings.c
    distance = E.embedding.cosine_distance(vector)
    return (
        session.execute(
            query.add_columns((1 - distance).label("score"))
            .join(t.chunk_embeddings, E.chunk_id == C.id)
            .where(
                E.space == space,
                E.dimension == config.dimension,
                distance <= 1 - config.min_similarity,
            )
            .order_by(distance, C.id)
            .limit(config.candidates)
        )
        .mappings()
        .all()
    )


def keyword(session, config, request, query):
    simple = literal_column("'simple'::regconfig")
    lexemes = sorted(terms(request.query) - STOP)[:30]
    if not lexemes:
        return []
    search = func.websearch_to_tsquery(simple, " OR ".join(lexemes))
    document = func.to_tsvector(simple, C.body)
    exact_ids = [key.lower() for key in IDENTIFIER.findall(request.query)[:8]]
    matched = document.op("@@")(search)
    score = func.ts_rank_cd(document, search)
    if exact_ids:
        split = func.regexp_split_to_array(func.lower(C.body), "[^[:alnum:]_-]+")
        exact = or_(
            *(func.array_position(split, value).is_not(None) for value in exact_ids)
        )
        matched = or_(exact, matched)
        score = score + case((exact, 2), else_=0)
    return (
        session.execute(
            query.add_columns(score.label("score"))
            .where(matched)
            .order_by(score.desc(), C.id)
            .limit(config.candidates)
        )
        .mappings()
        .all()
    )


def fuse(ranked_lists):
    entries, scores = {}, {}
    for rows in ranked_lists:
        for position, row in enumerate(rows, 1):
            key = row["id"]
            entries[key] = row
            scores[key] = scores.get(key, 0) + 1 / (60 + position)
    return [
        (entries[key], scores[key])
        for key in sorted(scores, key=lambda item: (-scores[item], str(item)))
    ]


@lru_cache(maxsize=1)
def cross_encoder(path, device):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(
        path,
        device=device,
        trust_remote_code=False,
        local_files_only=True,
        model_kwargs={"use_safetensors": True},
        max_length=512,
    )


def rerank(config, question, rows):
    candidates = list(enumerate(rows[: config.candidates], 1))
    if config.rerank == "none":
        return candidates, "disabled"
    if config.rerank == "cross-encoder":
        try:
            model = cross_encoder(local_path(config.local_reranker), config.device)
            results = model.predict(
                [(question, row[0]["body"]) for _, row in candidates],
                batch_size=8,
                show_progress_bar=False,
            )
            return [
                item
                for _, item in sorted(
                    zip(results, candidates, strict=True),
                    key=lambda pair: (-pair[0], pair[1][0]),
                )
            ], "cross-encoder"
        except Exception:
            return candidates, "unavailable"
    keys = terms(question) - STOP
    return sorted(
        candidates,
        key=lambda entry: (-len(keys & terms(entry[1][0]["body"])), entry[0]),
    ), "overlap"


def retrieve(session, config, actor, request, mode):
    started = perf_counter()
    owned_kb(session, actor, request.source_type, request.knowledge_base_id)
    query = scope(request)
    groups = []
    if mode in {"semantic", "hybrid"}:
        groups.append(semantic(session, config, request, query))
    if mode in {"keyword", "hybrid"}:
        groups.append(keyword(session, config, request, query))
    ranked = (
        fuse(groups)
        if mode == "hybrid"
        else [(r, float(r["score"])) for r in groups[0]]
    )
    ordered, reranked = (
        rerank(config, request.query, ranked) if ranked else ([], "empty")
    )
    evidence = []
    for position, (before, (row, score)) in enumerate(
        ordered[: request.top_k or config.top_k], 1
    ):
        evidence.append(
            Evidence(
                id=row["id"],
                kind="document",
                source_type=request.source_type,
                text=row["body"],
                metadata={
                    "document_id": str(row["document_id"]),
                    "version_id": str(row["version_id"]),
                    "version": row["version"],
                    "title": row["title"],
                    "page": row["page"],
                    "section": row["section"],
                    "position": row["position"],
                    "published_at": row["created_at"].isoformat(),
                    "score": float(score),
                    "initial_rank": before,
                    "rank": position,
                },
            )
        )
    return evidence, {
        "retrieval_ms": (perf_counter() - started) * 1000,
        "reranking": reranked,
        "documents": len(evidence),
    }
