"""Source-specific deployment transitions with transactional serialization."""

from uuid import uuid4

from sqlalchemy import func, insert, select, update

from inventra_ai.ml.datasets.load import Unavailable, check_compatibility, load_dataset
from inventra_ai.ml.registry.artifacts import load
from inventra_ai.ml.registry.tables import model_deployments, model_versions

D = model_deployments.c
M = model_versions.c


def get_model(session, source, model_id):
    row = (
        session.execute(
            select(model_versions).where(M.source_type == source, M.id == model_id)
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise Unavailable("Model version is unavailable for this source")
    return dict(row)


def active_model(session, family, source):
    row = (
        session.execute(
            select(model_versions)
            .join(model_deployments, D.model_id == M.id)
            .where(
                D.family == family,
                D.source_type == source,
                D.status == "ACTIVE",
                D.ended_at.is_(None),
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise Unavailable("No active model exists for this family and source")
    return dict(row)


def event(session, model, status, admin_id=None):
    session.execute(
        insert(model_deployments).values(
            id=uuid4(),
            model_id=model["id"],
            family=model["family"],
            source_type=model["source_type"],
            status=status,
            admin_id=admin_id,
            created_at=func.clock_timestamp(),
        )
    )


def transition(session, config, source, model_id, status, admin_id):
    model = get_model(session, source, model_id)
    scope = f"ml:{source}:{model['family']}"
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(scope, 0))))
    last = session.scalar(
        select(D.status)
        .where(D.model_id == model_id)
        .order_by(D.created_at.desc(), D.id.desc())
        .limit(1)
    )
    if status == "ACTIVE":
        if last not in {"VALIDATED", "ACTIVE", "RETIRED"}:
            raise Unavailable("Model has no eligible evaluation")
        if source == "OPERATIONAL" and not model["contract"]["operational_eligible"]:
            raise Unavailable(
                "Operational evaluation acceptance criteria are unavailable"
            )
        data = load_dataset(session, config, model["family"], source)
        check_compatibility(data, model["contract"])
        load(config.model_root, model)
    elif status == "RETIRED" and last not in {"ACTIVE", "RETIRED"}:
        raise Unavailable("Only deployed models can be retired")
    elif status == "REJECTED" and last not in {"CANDIDATE", "VALIDATED"}:
        raise Unavailable("Only undeployed candidates can be rejected")
    if last == status and status != "ACTIVE":
        return model
    current = (
        session.execute(
            select(model_deployments).where(
                D.family == model["family"],
                D.source_type == source,
                D.status == "ACTIVE",
                D.ended_at.is_(None),
            )
        )
        .mappings()
        .one_or_none()
    )
    if current and current["model_id"] == model_id and status == "ACTIVE":
        return model
    if current and (status == "ACTIVE" or current["model_id"] == model_id):
        session.execute(
            update(model_deployments)
            .where(D.id == current["id"])
            .values(ended_at=func.clock_timestamp())
        )
        previous = (
            model
            if current["model_id"] == model_id
            else get_model(session, source, current["model_id"])
        )
        event(session, previous, "RETIRED", admin_id)
        if status == "RETIRED":
            return model
    event(session, model, status, admin_id)
    return model
