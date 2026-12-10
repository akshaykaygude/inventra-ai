"""Customer master lookup and search."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from inventra_ai.models import Customer
from inventra_ai.repositories.procurement import filter_equal, paginate, search
from inventra_ai.schemas.customer import CustomerFilters


def get(session: Session, customer_id: UUID, *, lock=False):
    return session.get(
        Customer, customer_id, with_for_update=lock, populate_existing=lock
    )


def by_code(session: Session, code: str):
    return session.scalar(select(Customer).where(Customer.code == code))


def list_customers(session: Session, filters: CustomerFilters):
    query = search(
        select(Customer),
        filters.search,
        Customer.code,
        Customer.name,
        Customer.business_name,
    )
    query = filter_equal(
        query,
        filters,
        is_active=Customer.is_active,
        country=Customer.country,
        customer_type=Customer.customer_type,
    )
    return paginate(
        session,
        query,
        Customer,
        filters,
        {
            "code": Customer.code,
            "name": func.lower(Customer.name),
            "created_at": Customer.created_at,
        },
    )
