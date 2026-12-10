"""PostgreSQL procurement and sales reporting aggregations."""

from sqlalchemy import Numeric, case, cast, distinct, func, select

from inventra_ai.repositories.orders import PURCHASE, SALES
from inventra_ai.repositories.procurement import filter_equal, search


def _orders(models, statement, filters, day):
    header = models.header
    statement = filter_equal(
        statement,
        filters,
        warehouse_id=header.warehouse_id,
        status=header.status,
        currency=header.currency,
        **{models.party_key: getattr(header, models.party_key)},
    )
    statement = search(statement, filters.search, header.order_number)
    if filters.date_from is not None:
        statement = statement.where(day >= filters.date_from)
    if filters.date_to is not None:
        statement = statement.where(day <= filters.date_to)
    return statement


def _page(session, query, filters, *keys):
    rows = query.subquery()
    total = session.scalar(select(func.count()).select_from(rows)) or 0
    order = [rows.c[key] for key in keys]
    if filters.sort_order == "desc":
        order = [column.desc() for column in order]
    items = (
        session.execute(
            select(rows)
            .order_by(*order)
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        .mappings()
        .all()
    )
    return items, total


def _line_facts(models, filters):
    header, item = models.header, models.item
    posted = getattr(item, models.cumulative)
    price = getattr(item, models.price)
    header_id = getattr(item, models.order_key)
    query = _orders(
        models,
        select(
            header.id.label("order_id"),
            header.currency,
            item.product_id,
            item.unit_of_measure,
            item.ordered_quantity.label("ordered_quantity"),
            posted.label("posted_quantity"),
            case(
                (header.status.in_(models.open_states), item.ordered_quantity - posted),
                else_=0,
            ).label("outstanding_quantity"),
            func.round(price * item.ordered_quantity, 2).label("ordered_value"),
            func.round(price * posted, 2).label("posted_value"),
        )
        .select_from(header)
        .outerjoin(item, header_id == header.id),
        filters,
        header.order_date,
    )
    if filters.product_id is not None:
        query = query.where(item.product_id == filters.product_id)
    return query.subquery()


def product_performance(session, models, filters):
    lines = _line_facts(models, filters)
    c = lines.c
    ordered, posted = func.sum(c.ordered_quantity), func.sum(c.posted_quantity)
    query = (
        select(
            c.product_id,
            c.unit_of_measure,
            c.currency,
            func.count(distinct(c.order_id)).label("order_count"),
            ordered.label("ordered_quantity"),
            posted.label("posted_quantity"),
            func.sum(c.outstanding_quantity).label("outstanding_quantity"),
            func.sum(c.ordered_value).label("ordered_value"),
            func.sum(c.posted_value).label("posted_value"),
            func.round(100 * posted / func.nullif(ordered, 0), 2).label(
                "completion_rate"
            ),
        )
        .where(c.product_id.is_not(None))
        .group_by(c.product_id, c.unit_of_measure, c.currency)
    )
    return _page(session, query, filters, "product_id", "currency", "unit_of_measure")


def currency_totals(session, models, filters):
    facts = _line_facts(models, filters).c
    return (
        session.execute(
            select(
                facts.currency,
                func.count(distinct(facts.order_id)).label("order_count"),
                func.coalesce(func.sum(facts.ordered_value), 0).label("ordered_value"),
                func.coalesce(func.sum(facts.posted_value), 0).label("posted_value"),
            )
            .group_by(facts.currency)
            .order_by(facts.currency)
        )
        .mappings()
        .all()
    )


def supplier_performance(session, filters):
    order, receipt, item = PURCHASE.header, PURCHASE.posting, PURCHASE.posting_item
    expected = order.expected_delivery_date
    dated = func.count().filter(expected.is_not(None))
    on_time = func.count().filter(receipt.posted_on <= expected)
    query = _orders(
        PURCHASE,
        select(
            order.supplier_id,
            order.currency,
            func.count().label("receipt_count"),
            func.round(func.avg(receipt.posted_on - order.confirmed_on), 2).label(
                "mean_lead_days"
            ),
            dated.label("receipts_with_expected_date"),
            on_time.label("on_time_receipts"),
            func.round(cast(100 * on_time, Numeric) / func.nullif(dated, 0), 2).label(
                "on_time_rate"
            ),
        )
        .select_from(receipt)
        .join(order, order.id == receipt.purchase_order_id),
        filters,
        receipt.posted_on,
    )
    if filters.product_id is not None:
        query = query.where(receipt.items.any(item.product_id == filters.product_id))
    return _page(
        session,
        query.group_by(order.supplier_id, order.currency),
        filters,
        "supplier_id",
        "currency",
    )


def daily_demand(session, filters):
    header, item = SALES.header, SALES.item
    day = header.confirmed_on
    query = _orders(
        SALES,
        select(
            day.label("demand_date"),
            item.product_id,
            item.unit_of_measure,
            header.currency,
            func.count().label("order_count"),
            func.sum(item.ordered_quantity).label("ordered_quantity"),
        )
        .select_from(header)
        .join(item, item.sales_order_id == header.id),
        filters,
        day,
    )
    query = query.where(day.is_not(None), header.status != "CANCELLED")
    if filters.product_id is not None:
        query = query.where(item.product_id == filters.product_id)
    return _page(
        session,
        query.group_by(day, item.product_id, item.unit_of_measure, header.currency),
        filters,
        "demand_date",
        "product_id",
        "currency",
        "unit_of_measure",
    )
