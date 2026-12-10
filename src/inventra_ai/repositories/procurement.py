"""Shared supplier listing queries."""

from sqlalchemy import func, or_, select


def search(query, term, *columns):
    if term is None:
        return query
    return query.where(
        or_(*(column.icontains(term, autoescape=True) for column in columns))
    )


def filter_equal(query, filters, **columns):
    for field, column in columns.items():
        value = getattr(filters, field)
        if value is not None:
            query = query.where(column == value)
    return query


def paginate(session, query, model, filters, sort_columns):
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    column = sort_columns[filters.sort_by]
    order = column.desc() if filters.sort_order == "desc" else column.asc()
    rows = session.scalars(
        query.order_by(order, model.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    return list(rows), total


def update(record, changes):
    for field, value in changes.items():
        setattr(record, field, value)
