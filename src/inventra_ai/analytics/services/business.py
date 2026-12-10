"""Business metrics over one published reporting snapshot."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from statistics import mean, median, pstdev

from sqlalchemy import and_, func, select

from inventra_ai.analytics.metrics import growth, ratio
from inventra_ai.analytics.statistics.describe import describe
from inventra_ai.data_engineering.contracts import analytics as a
from inventra_ai.models.reorder_policy import ReorderPolicy

UNIT = "unit_of_measure"
SCOPE = ("product_id", "warehouse_id", UNIT)
DEMAND = (
    *SCOPE,
    "date",
    "confirmed_demand_quantity",
    "fulfilled_quantity",
    "demand_observed",
)
STOCK = (*SCOPE, "date", "quantity_on_hand", "eligible_quantity", "history_kind")
EXPIRY = (
    *STOCK,
    "batch_id",
    "expiry_date",
    "manufacturing_date",
    "expiry_classification",
)
RECEIPTS = (
    *SCOPE,
    "supplier_id",
    "purchase_order_item_id",
    "date",
    "quantity",
    "unit_purchase_price",
    "currency",
    "lead_time_days",
    "delivery_delay_days",
)
MOVEMENTS = (
    *SCOPE,
    "transaction_id",
    "date",
    "quantity",
    "direction",
    "transaction_type",
)
OPEN = {"CONFIRMED", "PARTIALLY_RECEIVED"}


def groups(rows, fields):
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(row[field] for field in fields)].append(row)
    return grouped


def combine(rows, keys, metrics):
    return [
        dict(zip(keys, key, strict=True)) | summarize(values, metrics)
        for key, values in sorted(groups(rows, keys).items())
    ]


def summarize(rows, metrics):
    return {
        field: sum(row[field] for row in rows if row[field] is not None)
        if any(row[field] is not None for row in rows)
        else None
        for field in metrics
    }


def period(day, grain):
    if grain == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1) if grain == "month" else day


def fulfillment(rows):
    values = summarize(rows, ("ordered_quantity", "posted_quantity"))
    return values | {
        "fulfillment_rate": ratio(values["posted_quantity"], values["ordered_quantity"])
    }


def sales(repo, *, detail=False, trends=False):
    dimensions = (
        ("product_id", "warehouse_id", UNIT, "currency")
        if detail
        else (UNIT, "currency")
    )
    fulfilled = repo.values(a.fact_sales_dispatches, dimensions, period=trends)
    cohorts = [row for row in repo.cohorts(False) if row["status"] != "CANCELLED"]
    for row in cohorts:
        row["period"] = period(row["confirmed_on"], repo.filters.grain)
    keys = (("period",) if trends else ()) + dimensions
    posted = {tuple(row[field] for field in keys): row for row in fulfilled}
    orders = groups(cohorts, keys)
    breakdown = []
    for key in sorted(posted.keys() | orders.keys()):
        payments = posted.get(key, {})
        cohort = fulfillment(orders.get(key, []))
        breakdown.append(
            dict(zip(keys, key, strict=True))
            | {
                "gross_fulfilled_sales_value": payments.get("value"),
                "fulfilled_sales_quantity": payments.get("quantity"),
                "confirmed_demand_quantity": cohort["ordered_quantity"],
                "cohort_fulfilled_quantity": cohort["posted_quantity"],
                "order_fulfillment_rate": cohort["fulfillment_rate"],
            }
        )
    if trends:
        for rows in groups(breakdown, dimensions).values():
            previous, previous_period = None, None
            for row in rows:
                value = row["gross_fulfilled_sales_value"]
                before_period = period(
                    row["period"] - timedelta(days=1), repo.filters.grain
                )
                row["sales_growth_rate"] = (
                    growth(value, previous)
                    if value is not None and previous_period == before_period
                    else None
                )
                previous, previous_period = value, row["period"]
    return breakdown


def sales_products(repo, *, by_warehouse=False):
    products = {row["id"]: row for row in repo.products()}
    rows = sales(repo, detail=True)
    if not by_warehouse:
        rows = combine(
            rows,
            ("product_id", UNIT, "currency"),
            (
                "gross_fulfilled_sales_value",
                "fulfilled_sales_quantity",
                "confirmed_demand_quantity",
                "cohort_fulfilled_quantity",
            ),
        )
        for row in rows:
            row["order_fulfillment_rate"] = ratio(
                row["cohort_fulfilled_quantity"], row["confirmed_demand_quantity"]
            )
    for row in rows:
        product = products[row["product_id"]]
        row.update(product_name=product["name"], category_id=product["category_id"])
    ordered = sorted(
        rows,
        key=lambda r: (
            r["currency"],
            r["gross_fulfilled_sales_value"] is None,
            -(r["gross_fulfilled_sales_value"] or 0),
            r["product_id"],
            r.get("warehouse_id"),
        ),
    )
    if not by_warehouse:
        for compatible in groups(ordered, ("currency", UNIT)).values():
            ranked = [
                r for r in compatible if r["gross_fulfilled_sales_value"] is not None
            ]
            for index, row in enumerate(ranked, 1):
                row.update(top_rank=index, low_rank=len(ranked) - index + 1)
    return ordered


def demand_history(repo):
    return repo.facts(a.fact_daily_demand, DEMAND)


def stock_history(repo):
    return repo.facts(a.fact_inventory_daily_snapshot, STOCK)


def inventory(repo):
    rows, day = repo.snapshot(a.fact_inventory_daily_snapshot, STOCK)
    demand = groups(demand_history(repo), SCOPE)
    history = groups(stock_history(repo), SCOPE)
    policy = ReorderPolicy.__table__.c
    policies = {}
    if repo.source == "OPERATIONAL" and day == repo.freshness.observed_through:
        stock = a.fact_inventory_daily_snapshot.c
        applicable = (
            select(stock.product_id, stock.warehouse_id)
            .where(
                *repo.conditions(a.fact_inventory_daily_snapshot, dated=False),
                stock.date == day,
            )
            .subquery()
        )
        matches = repo.rows(
            select(
                policy.product_id,
                policy.warehouse_id,
                policy.reorder_point,
                policy.maximum_stock,
            )
            .join(
                applicable,
                and_(
                    applicable.c.product_id == policy.product_id,
                    applicable.c.warehouse_id == policy.warehouse_id,
                ),
            )
            .where(policy.is_active)
        )
        policies = {(r["product_id"], r["warehouse_id"]): r for r in matches}
    for row in rows:
        scope = tuple(row[key] for key in SCOPE)
        scope_demand = demand.get(scope, [])
        observed = [
            r["confirmed_demand_quantity"] for r in scope_demand if r["demand_observed"]
        ]
        average = mean(observed) if observed else None
        physical, eligible = row["quantity_on_hand"], row["eligible_quantity"]
        previous = [r["quantity_on_hand"] for r in history.get(scope, [])]
        rule = policies.get(scope[:2])
        row.update(
            blocked_quantity=physical - eligible if eligible is not None else None,
            average_daily_demand=average,
            observed_demand_days=len(observed),
            inventory_coverage_days=ratio(physical, average),
            quantity_turnover_proxy=ratio(
                sum(r["fulfilled_quantity"] for r in scope_demand),
                mean(previous) if previous and scope_demand else None,
            ),
            low_stock=physical <= rule["reorder_point"] if rule else None,
            excess_stock=physical > rule["maximum_stock"]
            if rule and rule["maximum_stock"] is not None
            else None,
        )
    return rows, day


def stockouts(repo):
    return [
        dict(zip(SCOPE, scope, strict=True))
        | {
            "observed_days": len(rows),
            "stockout_days": sum(r["quantity_on_hand"] == 0 for r in rows),
            "stockout_frequency": ratio(
                sum(r["quantity_on_hand"] == 0 for r in rows), len(rows)
            ),
        }
        for scope, rows in sorted(groups(stock_history(repo), SCOPE).items())
    ]


def stock_totals(rows, fields):
    output = []
    for scope, values in sorted(groups(rows, fields).items()):
        physical = sum(row["quantity_on_hand"] for row in values)
        eligible = [row["eligible_quantity"] for row in values]
        known = sum(value is not None for value in eligible)
        available = sum(eligible) if known == len(eligible) else None
        output.append(
            dict(zip(fields, scope, strict=True))
            | {
                "quantity_on_hand": physical,
                "eligible_quantity": available,
                "blocked_quantity": physical - available
                if available is not None
                else None,
                "known_eligibility_rows": known,
                "snapshot_rows": len(values),
            }
        )
    return output


def expiry(repo, *, calendar=False):
    rows, day = repo.snapshot(a.fact_batch_expiry_snapshot, EXPIRY)
    demand = groups(demand_history(repo), SCOPE)
    upcoming = []
    for row in rows:
        if row["quantity_on_hand"] <= 0:
            continue
        expires = row["expiry_date"]
        remaining = (expires - day).days if expires is not None else None
        history = demand.get(tuple(row[key] for key in SCOPE), [])
        observed = [
            r["confirmed_demand_quantity"] for r in history if r["demand_observed"]
        ]
        remaining_life = (
            (expires - row["manufacturing_date"]).days
            if expires and row["manufacturing_date"]
            else None
        )
        coverage = ratio(row["quantity_on_hand"], mean(observed) if observed else None)
        if calendar and (remaining is None or remaining < 0):
            continue
        upcoming.append(
            row
            | {
                "days_until_expiry": remaining,
                "remaining_shelf_life_ratio": ratio(remaining, remaining_life),
                "inventory_coverage_days": coverage,
                "coverage_exceeds_shelf_life": coverage > remaining
                if coverage is not None and remaining is not None
                else None,
                "estimated_expiry_cost": None,
            }
        )
    return sorted(
        upcoming,
        key=lambda r: (
            r["expiry_date"] is None,
            r["expiry_date"],
            r["product_id"],
            r["warehouse_id"],
            r["batch_id"],
        ),
    ), day


def expiry_totals(rows, dimensions=(UNIT,)):
    result = []
    for key, values in sorted(groups(rows, dimensions).items()):
        row = dict(zip(dimensions, key, strict=True))
        known = [
            value for value in values if value["expiry_classification"] is not None
        ]
        for code in ("EXPIRED", "CRITICAL", "NEAR_EXPIRY"):
            row[code.lower() + "_quantity"] = (
                sum(
                    r["quantity_on_hand"]
                    for r in known
                    if r["expiry_classification"] == code
                )
                if known
                else None
            )
        row["unclassified_quantity"] = sum(
            r["quantity_on_hand"] for r in values if r["expiry_classification"] is None
        )
        row["estimated_expiry_cost"] = None
        result.append(row)
    return result


def procurement(repo, *, trends=False):
    dimensions = ("supplier_id", "product_id", "warehouse_id", UNIT, "currency")
    keys = (("period",) if trends else ()) + dimensions
    received = repo.values(a.fact_purchase_receipts, dimensions, period=trends)
    received = {tuple(r[k] for k in keys): r for r in received}
    cohorts = repo.cohorts(True)
    for row in cohorts:
        row["period"] = period(row["confirmed_on"], repo.filters.grain)
    orders = groups(cohorts, keys)
    source_receipts = repo.facts(a.fact_purchase_receipts, RECEIPTS)
    for row in source_receipts:
        row["period"] = period(row["date"], repo.filters.grain)
    lead_times = groups(source_receipts, keys)
    open_lines = (
        groups(repo.cohorts(True, open_orders=True), dimensions) if not trends else {}
    )
    result = []
    for key in sorted(orders.keys() | received.keys() | open_lines.keys()):
        order_rows = orders.get(key, [])
        qualifying = [r for r in order_rows if r["status"] != "CANCELLED"]
        receipt = received.get(key, {})
        rate = fulfillment(qualifying)
        order_groups = groups(qualifying, ("order_id",))
        completions = [
            [r["ordered_quantity"] == r["posted_quantity"] for r in lines]
            for lines in order_groups.values()
        ]
        outstanding = (
            open_lines.get(key, [])
            if not trends
            else [r for r in qualifying if r["status"] in OPEN]
        )
        result.append(
            dict(zip(keys, key, strict=True))
            | rate
            | {
                "received_quantity": receipt.get("quantity"),
                "purchase_receipt_value": receipt.get("value"),
                "weighted_purchase_price": ratio(
                    receipt.get("value"), receipt.get("quantity")
                ),
                "confirmed_orders": len(order_groups),
                "outstanding_quantity": sum(
                    r["ordered_quantity"] - r["posted_quantity"] for r in outstanding
                ),
                "closed_unreceived_quantity": sum(
                    r["ordered_quantity"] - r["posted_quantity"]
                    for r in order_rows
                    if r["status"] in {"CLOSED", "CANCELLED"}
                )
                if order_rows
                else None,
                "line_completion_rate": ratio(
                    sum(sum(lines) for lines in completions),
                    len(qualifying),
                ),
                "order_completion_rate": ratio(
                    sum(all(lines) for lines in completions),
                    len(order_groups),
                ),
                "lead_time_distribution_days": describe(
                    [r["lead_time_days"] for r in lead_times.get(key, [])],
                    repo.config.min_samples,
                ),
                "split_delivery_lines": sum(r["posting_count"] > 1 for r in qualifying),
                "partially_received_lines": sum(
                    0 < r["posted_quantity"] < r["ordered_quantity"] for r in qualifying
                ),
            }
        )
    return result


def suppliers(repo):
    receipts = repo.facts(a.fact_purchase_receipts, RECEIPTS)
    cohorts = repo.cohorts(True)
    keys = ("supplier_id", "product_id", UNIT, "currency")
    receipt_groups = groups(receipts, keys)
    cohort_groups = groups([r for r in cohorts if r["status"] != "CANCELLED"], keys)
    result = []
    minimum = repo.config.min_samples
    for key in sorted(receipt_groups.keys() | cohort_groups.keys()):
        rows = receipt_groups.get(key, [])
        orders = cohort_groups.get(key, [])
        lead = [r["lead_time_days"] for r in rows if r["lead_time_days"] is not None]
        delays = [
            r["delivery_delay_days"]
            for r in rows
            if r["delivery_delay_days"] is not None
        ]
        fill = fulfillment(orders)
        value = sum(
            (r["quantity"] * r["unit_purchase_price"]).quantize(
                Decimal(".01"), rounding="ROUND_HALF_UP"
            )
            for r in rows
        )
        result.append(
            dict(zip(keys, key, strict=True))
            | {
                "receipt_lines": len(rows),
                "lead_time_sample": len(lead),
                "on_time_sample": len(delays),
                "confirmation_sample": len(orders),
                "supplier_fill_rate": fill["fulfillment_rate"]
                if len(orders) >= minimum
                else None,
                "average_lead_time_days": mean(lead) if len(lead) >= minimum else None,
                "median_lead_time_days": median(lead) if len(lead) >= minimum else None,
                "lead_time_std_days": pstdev(lead) if len(lead) >= minimum else None,
                "on_time_delivery_rate": ratio(sum(d <= 0 for d in delays), len(delays))
                if len(delays) >= minimum
                else None,
                "delayed_delivery_frequency": ratio(
                    sum(d > 0 for d in delays), len(delays)
                )
                if len(delays) >= minimum
                else None,
                "partial_delivery_frequency": ratio(
                    sum(
                        r["posting_count"] > 1
                        or 0 < r["posted_quantity"] < r["ordered_quantity"]
                        for r in orders
                    ),
                    len(orders),
                )
                if len(orders) >= minimum
                else None,
                "weighted_purchase_price": ratio(
                    value, sum(r["quantity"] for r in rows)
                ),
            }
        )
    for candidates in groups(result, ("product_id", UNIT, "currency")).values():
        ranked = sorted(
            (r for r in candidates if r["on_time_delivery_rate"] is not None),
            key=lambda r: (-r["on_time_delivery_rate"], r["supplier_id"]),
        )
        for index, row in enumerate(ranked, 1):
            row["on_time_rank"] = index
        for row in candidates:
            row.setdefault("on_time_rank", None)
    return result


def movements(repo):
    rows = repo.facts(a.fact_stock_movements, MOVEMENTS)
    for row in rows:
        row["period"] = period(row["date"], repo.filters.grain)
    keys = ("period", "transaction_type", *SCOPE)
    results = []
    for key, values in sorted(groups(rows, keys).items()):
        results.append(
            dict(zip(keys, key, strict=True))
            | {
                "movement_lines": len(values),
                "transactions": len({r["transaction_id"] for r in values}),
                "net_quantity": sum(
                    r["quantity"] if r["direction"] == "IN" else -r["quantity"]
                    for r in values
                ),
            }
        )
    return results, [row for row in repo.transfers() if row["net_quantity"] != 0]


def warehouses(repo):
    location = a.dim_storage_location.c
    balance = repo.cached(
        "inventory_balances", ["storage_bin_id", "quantity_on_hand", "product_id"]
    )
    warehouse = a.dim_warehouse.c
    warehouse_filters = [warehouse.source_type == repo.source]
    if repo.filters.warehouse_id is not None:
        warehouse_filters.append(warehouse.id == repo.filters.warehouse_id)
    rows = repo.rows(
        select(warehouse.id.label("warehouse_id"), warehouse.name)
        .where(*warehouse_filters)
        .order_by(warehouse.id)
    )
    day = repo.freshness.observed_through
    if day is None or day > repo.end:
        return [
            row
            | {
                "active_bins": None,
                "occupied_bins": None,
                "occupied_active_bins": None,
                "occupied_bin_ratio": None,
                "occupancy_snapshot_date": None,
            }
            for row in rows
        ]
    warehouse_ids = [row["warehouse_id"] for row in rows]
    scope = (
        location.source_type == repo.source,
        location.warehouse_id.in_(warehouse_ids),
    )
    active_counts = dict(
        repo.session.execute(
            select(location.warehouse_id, func.count())
            .where(*scope, location.is_active)
            .group_by(location.warehouse_id)
        ).all()
    )
    occupied_counts = {
        row["warehouse_id"]: row
        for row in repo.rows(
            select(
                location.warehouse_id,
                func.count(func.distinct(location.id)).label("all_bins"),
                func.count(func.distinct(location.id))
                .filter(location.is_active)
                .label("active"),
            )
            .join(balance, balance.c.storage_bin_id == location.id)
            .where(
                *scope,
                balance.c.quantity_on_hand > 0,
                *repo.product_conditions(balance.c.product_id),
            )
            .group_by(location.warehouse_id)
        )
    }
    for row in rows:
        key = row["warehouse_id"]
        active = active_counts.get(key, 0)
        occupied = occupied_counts.get(key, {})
        row.update(
            active_bins=active,
            occupied_bins=occupied.get("all_bins", 0),
            occupied_active_bins=occupied.get("active", 0),
            occupied_bin_ratio=ratio(occupied.get("active", 0), active),
            occupancy_snapshot_date=day,
        )
    return rows
