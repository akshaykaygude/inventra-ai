"""Source-scoped analytical reads with bounded result sets."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import case, cast, func, select, text

from inventra_ai.analytics.schemas import Freshness
from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.data_engineering.contracts.sources import source_table
from inventra_ai.services.catalog import CatalogValidationError


class AnalyticsRepository:
    def __init__(self, session, filters, config):
        self.session = session
        self.filters = filters
        self.config = config
        self.zone = ZoneInfo(config.business_timezone)
        session.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        )
        session.execute(
            select(
                func.set_config("statement_timeout", str(config.query_timeout_ms), True)
            )
        )
        self.freshness = self._freshness()
        today = datetime.now(self.zone).date()
        self.end = filters.date_to or self.freshness.observed_through or today
        if not date(1900, 1, 1) <= self.end <= date(9998, 12, 31):
            raise CatalogValidationError("Report end date is out of bounds")
        self.start = filters.date_from or self.end - timedelta(
            days=config.default_days - 1
        )
        if not 0 <= (self.end - self.start).days < config.max_days:
            raise CatalogValidationError("Invalid reporting date range")

    @property
    def source(self):
        return self.filters.source_type

    def rows(self, statement, *, bound=None):
        limit = self.config.max_analysis_rows if bound is None else bound
        result = self.session.execute(statement.limit(limit + 1)).mappings().all()
        if len(result) > limit:
            raise CatalogValidationError(
                "Report exceeds the row limit. Narrow the filters."
            )
        return [dict(row) for row in result]

    def _freshness(self):
        runs = a.pipeline_runs
        row = (
            self.session.execute(
                select(
                    runs.c.id,
                    runs.c.completed_at,
                    runs.c.schema_version,
                    runs.c.provenance,
                )
                .where(runs.c.source_type == self.source, runs.c.status == "SUCCESS")
                .order_by(runs.c.completed_at.desc(), runs.c.id)
                .limit(1)
            )
            .mappings()
            .first()
        )
        if row is None:
            return Freshness(status="unavailable")
        quality = a.data_quality_results.c
        failures = dict(
            self.session.execute(
                select(quality.severity, func.count())
                .where(quality.run_id == row["id"], ~quality.passed)
                .group_by(quality.severity)
            ).all()
        )
        provenance = row["provenance"]
        observed = provenance.get("observed_through")
        completed = row["completed_at"]
        return Freshness(
            status="stale"
            if datetime.now(UTC) - completed
            > timedelta(days=self.config.freshness_days)
            else "fresh",
            last_success_at=completed,
            observed_through=date.fromisoformat(observed)
            if observed
            else completed.astimezone(self.zone).date(),
            run_id=row["id"],
            schema_version=row["schema_version"],
            source_identity=provenance.get("source_identity"),
            failed_quality_checks=failures,
        )

    def product_conditions(self, product_id):
        p = a.dim_product.c
        if self.filters.product_id is not None:
            yield product_id == self.filters.product_id
        if self.filters.category_id is not None:
            yield product_id.in_(
                select(p.id).where(
                    p.source_type == self.source,
                    p.category_id == self.filters.category_id,
                )
            )

    def conditions(self, table, *, dated=True):
        c = table.c
        yield c.source_type == self.source
        if dated:
            yield c.date.between(self.start, self.end)
        if "product_id" in c:
            yield from self.product_conditions(c.product_id)
        for name in ("warehouse_id", "supplier_id", "currency"):
            value = getattr(self.filters, name)
            if name in c and value is not None:
                yield c[name] == value

    def facts(self, table, fields, *, dated=True):
        return self.rows(
            select(*(table.c[name] for name in fields))
            .where(*self.conditions(table, dated=dated))
            .order_by(*table.primary_key)
        )

    def cached(self, name, fields):
        cache = a.source_records.c
        contract = source_table(name)
        return (
            select(
                cache.id,
                *(
                    cast(cache.payload[field].astext, contract.c[field].type).label(
                        field
                    )
                    for field in fields
                ),
            )
            .where(cache.source_type == self.source, cache.source_table == name)
            .subquery()
        )

    def bucket(self, column):
        if self.filters.grain == "day":
            return column
        return cast(func.date_trunc(self.filters.grain, column), column.type)

    def values(self, table, group=(), *, period=False):
        c = table.c
        fields = [c[key] for key in group]
        if period:
            fields.insert(0, self.bucket(c.date).label("period"))
        price = (
            c.unit_selling_price
            if table is a.fact_sales_dispatches
            else c.unit_purchase_price
        )
        where = list(self.conditions(table))
        return self.rows(
            select(
                *fields,
                func.sum(c.quantity).label("quantity"),
                func.sum(func.round(c.quantity * price, 2)).label("value"),
                func.count().label("lines"),
            )
            .where(*where)
            .group_by(*fields)
            .order_by(*fields)
        )

    def products(self):
        p = a.dim_product.c
        return self.rows(
            select(p.id, p.name, p.category_id, p.created_at)
            .where(p.source_type == self.source, *self.product_conditions(p.id))
            .order_by(p.id)
        )

    def snapshot_date(self, table):
        return self.session.scalar(
            select(func.max(table.c.date)).where(
                table.c.source_type == self.source, table.c.date <= self.end
            )
        )

    def snapshot(self, table, fields):
        day = self.snapshot_date(table)
        if day is None:
            return [], None
        return self.rows(
            select(*(table.c[name] for name in fields))
            .where(*self.conditions(table, dated=False), table.c.date == day)
            .order_by(*table.primary_key)
        ), day

    def cohorts(self, purchase, *, open_orders=False):
        prefix = "purchase" if purchase else "sales"
        fields = ["confirmed_on", "warehouse_id", "currency"]
        if purchase:
            fields += ["supplier_id"]
        orders = self.cached(prefix + "_orders", fields)
        items = self.cached(
            prefix + "_order_items",
            [
                prefix + "_order_id",
                "product_id",
                "ordered_quantity",
                "unit_of_measure",
            ],
        )
        events = self.cached(
            prefix + "_order_events", ["order_id", "created_at", "new_status"]
        )
        event_date = cast(
            func.timezone(self.config.business_timezone, events.c.created_at),
            a.dim_date.c.date.type,
        )
        status = (
            select(events.c.order_id, events.c.new_status)
            .where(event_date <= self.end)
            .distinct(events.c.order_id)
            .order_by(events.c.order_id, events.c.created_at.desc(), events.c.id.desc())
            .subquery()
        )
        posted = a.fact_purchase_receipts if purchase else a.fact_sales_dispatches
        c = posted.c
        item_id = c[prefix + "_order_item_id"]
        documents = (
            self.cached("goods_receipt_items", ["goods_receipt_id"])
            if purchase
            else None
        )
        posted_quantity = (
            select(
                item_id.label("item_id"),
                func.sum(c.quantity).label("quantity"),
                func.count(
                    func.distinct(
                        documents.c.goods_receipt_id
                        if documents is not None
                        else c.transaction_id
                    )
                ).label("posting_count"),
            )
            .where(c.source_type == self.source, c.date <= self.end)
            .group_by(item_id)
        )
        if documents is not None:
            posted_quantity = posted_quantity.outerjoin(
                documents, documents.c.id == c.id
            )
        posted_quantity = posted_quantity.subquery()
        where = [*self.product_conditions(items.c.product_id)]
        if open_orders:
            where.extend(
                (
                    orders.c.confirmed_on <= self.end,
                    status.c.new_status.in_(("CONFIRMED", "PARTIALLY_RECEIVED")),
                )
            )
        else:
            where.append(orders.c.confirmed_on.between(self.start, self.end))
        for field in ("warehouse_id", "supplier_id", "currency"):
            value = getattr(self.filters, field)
            if value is not None and field in orders.c:
                where.append(orders.c[field] == value)
        fields = [orders.c[field] for field in fields]
        return self.rows(
            select(
                orders.c.id.label("order_id"),
                *fields,
                items.c.product_id,
                items.c.unit_of_measure,
                items.c.ordered_quantity,
                func.coalesce(posted_quantity.c.quantity, 0).label("posted_quantity"),
                func.coalesce(posted_quantity.c.posting_count, 0).label(
                    "posting_count"
                ),
                status.c.new_status.label("status"),
            )
            .join(items, orders.c.id == items.c[prefix + "_order_id"])
            .outerjoin(status, orders.c.id == status.c.order_id)
            .outerjoin(posted_quantity, items.c.id == posted_quantity.c.item_id)
            .where(*where)
        )

    def transfers(self):
        c = a.fact_stock_movements.c
        signed = case((c.direction == "IN", c.quantity), else_=-c.quantity)
        tx = select(c.transaction_id).where(
            *self.conditions(a.fact_stock_movements), c.transaction_type == "TRANSFER"
        )
        return self.rows(
            select(
                c.transaction_id,
                c.product_id,
                c.unit_of_measure,
                func.sum(signed).label("net_quantity"),
            )
            .where(c.source_type == self.source, c.transaction_id.in_(tx))
            .group_by(c.transaction_id, c.product_id, c.unit_of_measure)
        )
