"""Owner-scoped documents and atomic version publication."""

import hashlib
from uuid import uuid4

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from inventra_ai.genai.chunking.split import chunks
from inventra_ai.genai.contracts.types import Unavailable
from inventra_ai.genai.documents.parsing import parse
from inventra_ai.genai.embeddings.vectors import embed, embedding_space
from inventra_ai.genai.vectorstore import tables as t
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound

K, D, V, C = (
    item.c
    for item in (t.knowledge_bases, t.documents, t.document_versions, t.document_chunks)
)


def owned_kb(session, actor, source, kb_id, *, lock=False):
    query = select(t.knowledge_bases).where(
        K.owner_id == actor, K.source_type == source, K.id == kb_id
    )
    row = (
        session.execute(query.with_for_update() if lock else query)
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise CatalogNotFound("Knowledge base not found")
    return dict(row)


def owned_document(session, actor, source, document_id):
    row = (
        session.execute(
            select(t.documents)
            .join(t.knowledge_bases, D.knowledge_base_id == K.id)
            .where(D.id == document_id, K.owner_id == actor, K.source_type == source)
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise CatalogNotFound("Document not found")
    return dict(row)


def latest_version(session, document_id):
    return (
        session.execute(
            select(t.document_versions)
            .where(V.document_id == document_id)
            .order_by(V.version.desc())
            .limit(1)
        )
        .mappings()
        .one_or_none()
    )


def begin_run(session, kb_id):
    run_id = uuid4()
    session.execute(
        insert(t.ingestion_runs).values(
            id=run_id,
            knowledge_base_id=kb_id,
            status="PENDING",
            result={},
        )
    )
    session.execute(
        update(t.ingestion_runs)
        .where(t.ingestion_runs.c.id == run_id)
        .values(
            status="PROCESSING",
            updated_at=func.now(),
        )
    )
    return run_id


def end_run(session, run_id, status, result, version_id=None):
    session.execute(
        update(t.ingestion_runs)
        .where(t.ingestion_runs.c.id == run_id)
        .values(
            status=status,
            result=result,
            version_id=version_id,
            updated_at=func.now(),
        )
    )
    return {"id": run_id, "status": status, "version_id": version_id, **result}


def index_rows(session, config, source, rows):
    if not rows:
        return 0
    space, contract = embedding_space(config)
    E = t.chunk_embeddings.c
    existing = set(
        session.scalars(
            select(E.chunk_id).where(
                E.space == space,
                E.chunk_id.in_([row["id"] for row in rows]),
            )
        )
    )
    missing = [row for row in rows if row["id"] not in existing]
    if not missing:
        return 0
    values = embed(config, source, [row["body"] for row in missing])
    session.execute(
        pg_insert(t.chunk_embeddings).on_conflict_do_nothing(
            constraint="uq_genai_embedding"
        ),
        [
            dict(
                id=uuid4(),
                chunk_id=row["id"],
                space=space,
                configuration=contract,
                dimension=config.dimension,
                embedding=vector,
            )
            for row, vector in zip(missing, values, strict=True)
        ],
    )
    return len(missing)


def ingest(session, config, actor, source, kb_id, blob, filename):
    owned_kb(session, actor, source, kb_id, lock=True)
    run_id = begin_run(session, kb_id)
    try:
        with session.begin_nested():
            result, version_id = publish(session, config, source, kb_id, blob, filename)
    except Unavailable as error:
        return end_run(session, run_id, "FAILED", {"reason": str(error)})
    return end_run(session, run_id, "COMPLETED", result, version_id)


def publish(session, config, source, kb_id, blob, filename):
    title, fmt, blocks = parse(blob, filename, config)
    checksum = hashlib.sha256(blob).hexdigest()
    doc = (
        session.execute(
            select(t.documents).where(D.knowledge_base_id == kb_id, D.title == title)
        )
        .mappings()
        .one_or_none()
    )
    if doc and (doc["archived_at"] or doc["format"] != fmt):
        raise Unavailable("Document title is archived or already uses another format")
    doc_id = doc["id"] if doc else uuid4()
    prior = latest_version(session, doc_id)
    duplicate = session.scalar(
        select(V.id).where(
            V.document_id == doc_id,
            V.checksum == checksum,
        )
    )
    if duplicate:
        return {"document_id": str(doc_id), "duplicate": True}, duplicate
    pieces = chunks(blocks, config)
    count = session.scalar(
        select(func.count())
        .select_from(t.document_chunks)
        .join(t.document_versions, C.version_id == V.id)
        .join(t.documents, V.document_id == D.id)
        .where(D.knowledge_base_id == kb_id)
    )
    if count + len(pieces) > config.max_kb_chunks:
        raise Unavailable("Knowledge base exceeds its retained chunk limit")
    if not doc:
        session.execute(
            insert(t.documents).values(
                id=doc_id,
                title=title,
                format=fmt,
                knowledge_base_id=kb_id,
            )
        )
    version_id = uuid4()
    session.execute(
        insert(t.document_versions).values(
            id=version_id,
            document_id=doc_id,
            version=prior["version"] + 1 if prior else 1,
            checksum=checksum,
        )
    )
    rows = [
        dict(
            id=uuid4(),
            version_id=version_id,
            position=index,
            body=piece.text,
            page=piece.page,
            section=piece.section,
            fingerprint=hashlib.sha256(piece.text.encode()).hexdigest(),
        )
        for index, piece in enumerate(pieces)
    ]
    session.execute(insert(t.document_chunks), rows)
    embedded = index_rows(session, config, source, rows)
    return {
        "document_id": str(doc_id),
        "chunks": len(rows),
        "embeddings": embedded,
    }, version_id


def reindex(session, config, actor, source, document_id):
    doc = owned_document(session, actor, source, document_id)
    owned_kb(session, actor, source, doc["knowledge_base_id"], lock=True)
    doc = owned_document(session, actor, source, document_id)
    if doc["archived_at"]:
        raise CatalogConflict("Archived document cannot be reindexed")
    version = latest_version(session, document_id)
    if version is None:
        raise CatalogNotFound("Document version not found")
    run_id = begin_run(session, doc["knowledge_base_id"])
    try:
        with session.begin_nested():
            rows = (
                session.execute(
                    select(t.document_chunks)
                    .where(C.version_id == version["id"])
                    .order_by(C.position)
                    .limit(config.max_chunks + 1)
                )
                .mappings()
                .all()
            )
            if len(rows) > config.max_chunks:
                raise Unavailable("Document exceeds the current chunk limit")
            indexed = index_rows(session, config, source, rows)
    except Unavailable as error:
        return end_run(session, run_id, "FAILED", {"reason": str(error)}, version["id"])
    return end_run(session, run_id, "COMPLETED", {"embeddings": indexed}, version["id"])
