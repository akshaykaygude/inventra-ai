"""Customer writes and activity guard."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Customer
from inventra_ai.repositories import customer as repository
from inventra_ai.repositories.orders import SALES, has_open
from inventra_ai.repositories.procurement import update
from inventra_ai.schemas.customer import (
    CustomerCreate,
    CustomerResponse,
    CustomerUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write
from inventra_ai.services.supplier import validate_tax


def require_customer(record: Customer | None) -> Customer:
    if record is None:
        raise CatalogNotFound("Customer not found")
    return record


def get_customer(session: Session, customer_id: UUID, *, lock=False) -> Customer:
    return require_customer(repository.get(session, customer_id, lock=lock))


def create_customer(session: Session, data: CustomerCreate) -> CustomerResponse:
    with catalog_write(session):
        validate_tax(data.country, data.gstin)
        customer = Customer(**data.model_dump())
        session.add(customer)
        session.flush()
        return CustomerResponse.model_validate(customer)


def update_customer(
    session: Session, customer_id: UUID, data: CustomerUpdate
) -> CustomerResponse:
    with catalog_write(session):
        customer = get_customer(session, customer_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        validate_tax(
            changes.get("country", customer.country),
            changes.get("gstin", customer.gstin),
        )
        if (
            changes.get("is_active") is False
            and customer.is_active
            and has_open(
                session,
                SALES,
                party_id=customer_id,
            )
        ):
            raise CatalogConflict(
                "Close or fulfill the customer's open sales orders first"
            )
        update(customer, changes)
        session.flush()
        return CustomerResponse.model_validate(customer)
