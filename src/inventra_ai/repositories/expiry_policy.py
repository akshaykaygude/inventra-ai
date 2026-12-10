"""Policy lookup and atomic replacement."""

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from inventra_ai.models import ExpiryPolicy
from inventra_ai.schemas.expiry import ExpiryPolicyUpdate


def get_effective(session: Session, product_id: UUID | None) -> ExpiryPolicy | None:
    query = select(ExpiryPolicy)
    if product_id is None:
        return session.scalar(query.where(ExpiryPolicy.product_id.is_(None)))
    return session.scalar(
        query.where(
            (ExpiryPolicy.product_id == product_id) | ExpiryPolicy.product_id.is_(None)
        )
        .order_by(ExpiryPolicy.product_id.is_(None))
        .limit(1)
    )


def upsert(
    session: Session, product_id: UUID | None, data: ExpiryPolicyUpdate
) -> ExpiryPolicy:
    changes = data.model_dump()
    statement = insert(ExpiryPolicy).values(product_id=product_id, **changes)
    return session.scalars(
        statement.on_conflict_do_update(
            constraint="uq_expiry_policies_product",
            set_={**changes, "updated_at": func.clock_timestamp()},
        ).returning(ExpiryPolicy),
        execution_options={"populate_existing": True},
    ).one()


def remove_override(session: Session, product_id: UUID) -> None:
    session.execute(delete(ExpiryPolicy).where(ExpiryPolicy.product_id == product_id))
