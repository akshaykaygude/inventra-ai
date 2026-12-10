"""Post warehouse reorder thresholds with product-unit validation."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import ReorderPolicy
from inventra_ai.repositories import reorder_policy as repository
from inventra_ai.repositories.procurement import update
from inventra_ai.schemas.reorder_policy import (
    ReorderPolicyCreate,
    ReorderPolicyResponse,
    ReorderPolicyUpdate,
    valid_thresholds,
)
from inventra_ai.services.catalog import (
    CatalogNotFound,
    CatalogValidationError,
    catalog_write,
)
from inventra_ai.services.inventory_allocation import validate_unit
from inventra_ai.services.product import get_product
from inventra_ai.services.warehouse import get_warehouse


def get_policy(
    session: Session, policy_id: UUID, *, lock: bool = False
) -> ReorderPolicy:
    policy = repository.get(session, policy_id, lock=lock)
    if policy is None:
        raise CatalogNotFound("Reorder policy not found")
    return policy


def create_policy(session: Session, data: ReorderPolicyCreate) -> ReorderPolicyResponse:
    with catalog_write(session):
        product = get_product(session, data.product_id, lock=True)
        get_warehouse(session, data.warehouse_id, lock=True)
        validate_unit(
            product, data.minimum_stock, data.reorder_point, data.maximum_stock
        )
        policy = ReorderPolicy(**data.model_dump())
        session.add(policy)
        session.flush()
        return ReorderPolicyResponse.model_validate(policy)


def update_policy(
    session: Session,
    policy_id: UUID,
    data: ReorderPolicyUpdate,
) -> ReorderPolicyResponse:
    with catalog_write(session):
        existing = get_policy(session, policy_id)
        product = get_product(session, existing.product_id, lock=True)
        policy = get_policy(session, policy_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        thresholds = (
            changes.get("minimum_stock", policy.minimum_stock),
            changes.get("reorder_point", policy.reorder_point),
            changes.get("maximum_stock", policy.maximum_stock),
        )
        if not valid_thresholds(*thresholds):
            raise CatalogValidationError(
                "Thresholds must satisfy minimum <= reorder point <= maximum"
            )
        validate_unit(product, *thresholds)
        update(policy, changes)
        session.flush()
        return ReorderPolicyResponse.model_validate(policy)
