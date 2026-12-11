"""Bounded references to prior work in an authorized conversation."""

from sqlalchemy import select

from inventra_ai.agentic_ai.state import tables as t
from inventra_ai.genai.conversations import history


def summary(session, run, limit):
    if not run["conversation_id"] or not limit:
        return {}
    prior = history.owned(
        session,
        run["owner_id"],
        run["source_type"],
        run["conversation_id"],
    )
    if prior["archived_at"]:
        return {}
    questions = history.prior_questions(session, prior["id"], limit)
    r, rec = t.runs.c, t.recommendations.c
    scope = (
        r.owner_id == run["owner_id"],
        r.source_type == run["source_type"],
        r.conversation_id == prior["id"],
        r.id != run["id"],
    )
    rows = session.execute(
        select(r.id, r.workflow, r.status)
        .where(*scope)
        .order_by(r.created_at.desc(), r.id)
        .limit(limit)
    ).all()
    references = session.scalars(
        select(rec.id)
        .join(t.runs, rec.run_id == r.id)
        .where(*scope)
        .order_by(rec.created_at.desc(), rec.id)
        .limit(limit)
    )
    return {
        "prior_question_count": len(questions),
        "prior_runs": [
            {"id": str(row.id), "workflow": row.workflow, "status": row.status}
            for row in rows
        ],
        "prior_recommendation_ids": [str(identifier) for identifier in references],
    }
