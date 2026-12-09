"""Shared parameterized queries and updates for location repositories."""

from typing import TypeVar

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from inventra_ai.models.location import LocationFields
from inventra_ai.schemas.location import LocationFilters

Location = TypeVar("Location", bound=LocationFields)


def update(record: LocationFields, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(record, field, value)


def list_page(
    session: Session,
    model: type[Location],
    query: Select[tuple[Location]],
    filters: LocationFilters,
    search_columns: tuple[InstrumentedAttribute, ...] = (),
) -> tuple[list[Location], int]:
    """List rows and count them with identical parent and filter conditions."""
    if filters.search is not None:
        query = query.where(
            or_(
                *(
                    column.icontains(filters.search, autoescape=True)
                    for column in (model.code, model.name, *search_columns)
                )
            )
        )
    if filters.is_active is not None:
        query = query.where(model.is_active == filters.is_active)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    sort_columns = {
        "code": model.code,
        "name": func.lower(model.name),
        "created_at": model.created_at,
        "updated_at": model.updated_at,
    }
    column = sort_columns[filters.sort_by]
    ordering = column.desc() if filters.sort_order == "desc" else column.asc()
    rows = session.scalars(
        query.order_by(ordering, model.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    return list(rows), total
