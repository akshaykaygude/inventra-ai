"""Private conversations with immutable message chronology."""

from uuid import uuid4

from sqlalchemy import func, insert, select

from inventra_ai.genai.contracts.types import Unavailable
from inventra_ai.genai.vectorstore import tables as t
from inventra_ai.services.catalog import CatalogNotFound

C, M = t.conversations.c, t.conversation_messages.c


def owned(session, actor, source, conversation_id, *, lock=False):
    query = select(t.conversations).where(
        C.id == conversation_id,
        C.owner_id == actor,
        C.source_type == source,
    )
    row = (
        session.execute(query.with_for_update() if lock else query)
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise CatalogNotFound("Conversation not found")
    return dict(row)


def create(session, actor, source, name):
    return dict(
        session.execute(
            insert(t.conversations)
            .values(
                id=uuid4(),
                owner_id=actor,
                source_type=source,
                name=name,
            )
            .returning(t.conversations)
        )
        .mappings()
        .one()
    )


def active(session, actor, source, conversation_id):
    conversation = owned(session, actor, source, conversation_id, lock=True)
    if conversation["archived_at"]:
        raise Unavailable("Conversation is archived")
    return conversation


def prior_questions(session, conversation_id, limit):
    records = session.scalars(
        select(M.body)
        .where(
            M.conversation_id == conversation_id,
            M.role == "user",
        )
        .order_by(M.created_at.desc(), M.id)
        .limit(limit)
    )
    return [item["question"] for item in records]


def persist(session, conversation_id, role, body):
    session.execute(
        insert(t.conversation_messages).values(
            id=uuid4(),
            conversation_id=conversation_id,
            role=role,
            body=body,
            created_at=func.clock_timestamp(),
        )
    )
