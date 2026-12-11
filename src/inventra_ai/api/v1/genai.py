"""Active-Admin knowledge, retrieval and read-only assistant endpoints."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from starlette.concurrency import run_in_threadpool

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.api.v1.ml import Page, Size, item, listing
from inventra_ai.db.session import DatabaseUnavailable, db_session
from inventra_ai.genai.config import settings
from inventra_ai.genai.contracts.types import (
    Answer,
    Chat,
    Named,
    Search,
    SearchResult,
    Unavailable,
)
from inventra_ai.genai.conversations import history
from inventra_ai.genai.monitoring.summary import record, summarize, throttle
from inventra_ai.genai.providers.adapters import health
from inventra_ai.genai.rag.pipeline import answer
from inventra_ai.genai.retrieval.search import retrieve
from inventra_ai.genai.services import knowledge
from inventra_ai.genai.vectorstore import tables as t
from inventra_ai.ml.config import Source
from inventra_ai.models import Admin
from inventra_ai.services.catalog import CatalogConflict

router = APIRouter(
    prefix="/genai",
    tags=["genai"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)
Actor = Annotated[Admin, Depends(require_active_admin)]
K, D, V, ING, C, M, E = (
    table.c
    for table in (
        t.knowledge_bases,
        t.documents,
        t.document_versions,
        t.ingestion_runs,
        t.conversations,
        t.conversation_messages,
        t.rag_evaluation_runs,
    )
)


def config():
    try:
        return settings()
    except (OSError, ValueError, ValidationError):
        raise DatabaseUnavailable("GenAI configuration unavailable") from None


def failure(error):
    status = 429 if "rate limit" in str(error) else 409
    return HTTPException(status_code=status, detail=str(error))


@router.get("/knowledge-bases")
def bases(
    request: Request,
    actor: Actor,
    source_type: Source,
    page: Page = 1,
    page_size: Size = 25,
):
    query = select(t.knowledge_bases).where(
        K.owner_id == actor.id,
        K.source_type == source_type,
    )
    with db_session(request) as session:
        return listing(session, query, t.knowledge_bases, page, page_size)


@router.post("/knowledge-bases", status_code=201)
def create_base(request: Request, actor: Actor, source_type: Source, payload: Named):
    with db_session(request) as session:
        inserted = (
            session.execute(
                pg_insert(t.knowledge_bases)
                .values(
                    id=uuid4(),
                    owner_id=actor.id,
                    source_type=source_type,
                    name=payload.name,
                )
                .on_conflict_do_nothing(constraint="uq_genai_kb")
                .returning(t.knowledge_bases)
            )
            .mappings()
            .one_or_none()
        )
        if inserted is None:
            raise CatalogConflict("Knowledge base name already exists")
        session.commit()
        return dict(inserted)


@router.get("/knowledge-bases/{knowledge_base_id}")
def get_base(
    request: Request, actor: Actor, source_type: Source, knowledge_base_id: UUID
):
    with db_session(request) as session:
        return knowledge.owned_kb(session, actor.id, source_type, knowledge_base_id)


@router.patch("/knowledge-bases/{knowledge_base_id}")
def rename_base(
    request: Request,
    actor: Actor,
    source_type: Source,
    knowledge_base_id: UUID,
    payload: Named,
):
    with db_session(request) as session:
        knowledge.owned_kb(session, actor.id, source_type, knowledge_base_id, lock=True)
        if session.scalar(
            select(K.id).where(
                K.owner_id == actor.id,
                K.source_type == source_type,
                K.name == payload.name,
                K.id != knowledge_base_id,
            )
        ):
            raise CatalogConflict("Knowledge base name already exists")
        row = dict(
            session.execute(
                update(t.knowledge_bases)
                .where(K.id == knowledge_base_id)
                .values(name=payload.name, updated_at=func.now())
                .returning(t.knowledge_bases)
            )
            .mappings()
            .one()
        )
        session.commit()
        return row


def ingest_request(request, actor, source, kb, blob, filename):
    with db_session(request) as session:
        current = config()
        try:
            throttle(session, current, actor, source, ingestion=True)
            result = knowledge.ingest(
                session, current, actor, source, kb, blob, filename
            )
        except Unavailable as error:
            raise failure(error) from None
        session.commit()
        return result


@router.post("/knowledge-bases/{knowledge_base_id}/documents", status_code=202)
async def upload(
    request: Request,
    actor: Actor,
    source_type: Source,
    knowledge_base_id: UUID,
    filename: Annotated[str, Query(min_length=1, max_length=190)],
):
    maximum = config().max_document_bytes
    blob = bytearray()
    async for piece in request.stream():
        if len(blob) + len(piece) > maximum:
            raise HTTPException(status_code=413, detail="Document exceeds upload limit")
        blob.extend(piece)
    return await run_in_threadpool(
        ingest_request,
        request,
        actor.id,
        source_type,
        knowledge_base_id,
        bytes(blob),
        filename,
    )


@router.get("/knowledge-bases/{knowledge_base_id}/documents")
def documents(
    request: Request,
    actor: Actor,
    source_type: Source,
    knowledge_base_id: UUID,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        knowledge.owned_kb(session, actor.id, source_type, knowledge_base_id)
        return listing(
            session,
            select(t.documents).where(D.knowledge_base_id == knowledge_base_id),
            t.documents,
            page,
            page_size,
        )


@router.get("/documents/{document_id}")
def document(request: Request, actor: Actor, source_type: Source, document_id: UUID):
    with db_session(request) as session:
        doc = knowledge.owned_document(session, actor.id, source_type, document_id)
        current = knowledge.latest_version(session, document_id)
        return doc | {"current_version": dict(current) if current else None}


@router.get("/documents/{document_id}/versions")
def versions(
    request: Request,
    actor: Actor,
    source_type: Source,
    document_id: UUID,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        knowledge.owned_document(session, actor.id, source_type, document_id)
        return listing(
            session,
            select(t.document_versions).where(V.document_id == document_id),
            t.document_versions,
            page,
            page_size,
        )


@router.post("/documents/{document_id}/reindex")
def reindex(request: Request, actor: Actor, source_type: Source, document_id: UUID):
    with db_session(request) as session:
        try:
            current = config()
            throttle(session, current, actor.id, source_type, ingestion=True)
            result = knowledge.reindex(
                session, current, actor.id, source_type, document_id
            )
        except Unavailable as error:
            raise failure(error) from None
        session.commit()
        return result


@router.post("/documents/{document_id}/archive")
def archive_document(
    request: Request, actor: Actor, source_type: Source, document_id: UUID
):
    with db_session(request) as session:
        doc = knowledge.owned_document(session, actor.id, source_type, document_id)
        knowledge.owned_kb(
            session, actor.id, source_type, doc["knowledge_base_id"], lock=True
        )
        session.execute(
            update(t.documents)
            .where(D.id == document_id, D.archived_at.is_(None))
            .values(archived_at=func.now())
        )
        session.commit()
        return {"id": document_id, "archived": True}


def search_endpoint(mode):
    def search(request: Request, actor: Actor, payload: Search):
        current = config()
        with db_session(request) as session:
            try:
                throttle(session, current, actor.id, payload.source_type)
            except Unavailable as error:
                raise failure(error) from None
            try:
                evidence, details = retrieve(session, current, actor.id, payload, mode)
            except Unavailable as error:
                record(
                    session,
                    actor.id,
                    payload.source_type,
                    mode,
                    {"retrieval_failed": True, "status": "unavailable"},
                )
                session.commit()
                raise failure(error) from None
            run = record(session, actor.id, payload.source_type, mode, details)
            session.commit()
            return {"id": run, "items": evidence, "metrics": details}

    return search


for mode in ("semantic", "keyword", "hybrid"):
    router.add_api_route(
        "/search/" + mode,
        search_endpoint(mode),
        methods=["POST"],
        name="genai_" + mode,
        response_model=SearchResult,
    )


@router.post("/assistant/chat", response_model=Answer)
def chat(request: Request, actor: Actor, payload: Chat):
    with db_session(request) as session:
        try:
            result = answer(
                session,
                request.app.state.db_session_factory,
                config(),
                actor.id,
                payload,
                request.app.state.settings.business_timezone,
            )
        except Unavailable as error:
            raise failure(error) from None
        session.commit()
        return result


@router.post("/assistant/business-summary", response_model=Answer)
def business_summary(request: Request, actor: Actor, payload: Chat):
    if not payload.report:
        raise HTTPException(status_code=422, detail="An explicit report is required")
    return chat(request, actor, payload)


@router.post("/conversations", status_code=201)
def create_conversation(
    request: Request, actor: Actor, source_type: Source, payload: Named
):
    with db_session(request) as session:
        row = history.create(session, actor.id, source_type, payload.name)
        session.commit()
        return row


@router.get("/conversations")
def conversations(
    request: Request,
    actor: Actor,
    source_type: Source,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        return listing(
            session,
            select(t.conversations).where(
                C.owner_id == actor.id, C.source_type == source_type
            ),
            t.conversations,
            page,
            page_size,
        )


@router.get("/conversations/{conversation_id}")
def conversation(
    request: Request, actor: Actor, source_type: Source, conversation_id: UUID
):
    with db_session(request) as session:
        return history.owned(session, actor.id, source_type, conversation_id)


def change_conversation(request, actor, source, conversation_id, changes):
    with db_session(request) as session:
        history.owned(session, actor, source, conversation_id, lock=True)
        result = dict(
            session.execute(
                update(t.conversations)
                .where(C.id == conversation_id)
                .values(**changes, updated_at=func.now())
                .returning(t.conversations)
            )
            .mappings()
            .one()
        )
        session.commit()
        return result


@router.patch("/conversations/{conversation_id}")
def rename_conversation(
    request: Request,
    actor: Actor,
    source_type: Source,
    conversation_id: UUID,
    payload: Named,
):
    return change_conversation(
        request, actor.id, source_type, conversation_id, {"name": payload.name}
    )


@router.post("/conversations/{conversation_id}/archive")
def archive_conversation(
    request: Request, actor: Actor, source_type: Source, conversation_id: UUID
):
    return change_conversation(
        request,
        actor.id,
        source_type,
        conversation_id,
        {"archived_at": func.coalesce(C.archived_at, func.now())},
    )


@router.get("/conversations/{conversation_id}/messages")
def messages(
    request: Request,
    actor: Actor,
    source_type: Source,
    conversation_id: UUID,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        history.owned(session, actor.id, source_type, conversation_id)
        return listing(
            session,
            select(t.conversation_messages).where(M.conversation_id == conversation_id),
            t.conversation_messages,
            page,
            page_size,
        )


@router.get("/providers")
def providers(source_type: Source):
    return {"source_type": source_type, **health(config())}


@router.get("/ingestion-runs")
def runs(
    request: Request,
    actor: Actor,
    source_type: Source,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        query = (
            select(t.ingestion_runs)
            .join(t.knowledge_bases, ING.knowledge_base_id == K.id)
            .where(K.owner_id == actor.id, K.source_type == source_type)
        )
        return listing(session, query, t.ingestion_runs, page, page_size)


@router.get("/monitoring/summary")
def monitoring(request: Request, actor: Actor, source_type: Source):
    with db_session(request) as session:
        return {
            "providers": health(config()),
            **summarize(session, actor.id, source_type),
        }


@router.get("/evaluations")
def evaluations(
    request: Request,
    actor: Actor,
    source_type: Source,
    page: Page = 1,
    page_size: Size = 25,
):
    with db_session(request) as session:
        return listing(
            session,
            select(t.rag_evaluation_runs).where(
                E.owner_id == actor.id, E.source_type == source_type
            ),
            t.rag_evaluation_runs,
            page,
            page_size,
        )


@router.get("/evaluations/{evaluation_id}")
def evaluation(
    request: Request, actor: Actor, source_type: Source, evaluation_id: UUID
):
    with db_session(request) as session:
        return item(
            session,
            select(t.rag_evaluation_runs).where(
                E.id == evaluation_id,
                E.owner_id == actor.id,
                E.source_type == source_type,
            ),
        )
