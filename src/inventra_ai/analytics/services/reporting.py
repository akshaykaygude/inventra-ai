"""Dashboard composition, pagination, and statistical field allowlists."""

from collections import Counter
from decimal import Decimal
from uuid import UUID

from fastapi.encoders import jsonable_encoder

from inventra_ai.analytics.metrics import ratio
from inventra_ai.analytics.segmentation.classify import (
    abc,
    combine_segments,
    inactivity,
    xyz,
)
from inventra_ai.analytics.services import business as b
from inventra_ai.analytics.statistics.describe import correlation, describe
from inventra_ai.analytics.statistics.eda import explore
from inventra_ai.analytics.visualization.charts import figure
from inventra_ai.data_engineering.contracts import analytics as a


def wire(value):
    return jsonable_encoder(value, custom_encoder={Decimal: str})


def statistical_observations(repo):
    name = repo.filters.field
    if name in {"demand", "fulfilled"}:
        rows = b.demand_history(repo)
        field, other = "confirmed_demand_quantity", "fulfilled_quantity"
        return (rows, field, other) if name == "demand" else (rows, other, field)
    if name in {"physical", "eligible"}:
        rows = b.stock_history(repo)
        field, other = "quantity_on_hand", "eligible_quantity"
        return (rows, field, other) if name == "physical" else (rows, other, field)
    if name == "lead_time":
        rows = repo.facts(a.fact_purchase_receipts, b.RECEIPTS)
        for row in rows:
            row["product_unit"] = row[b.UNIT]
            row[b.UNIT] = "days"
        return rows, "lead_time_days", "delivery_delay_days"
    rows = repo.facts(a.fact_stock_movements, (*b.MOVEMENTS, "quantity_before"))
    return rows, "quantity", "quantity_before"


def statistics(repo):
    rows, field, other = statistical_observations(repo)
    return [
        {
            b.UNIT: unit,
            "field": field,
            "paired_field": other,
            "distribution": describe(
                [r[field] for r in group], repo.config.min_samples
            ),
            "correlation": correlation(
                [r[field] for r in group],
                [r[other] for r in group],
                repo.config.min_samples,
            ),
        }
        for (unit,), group in sorted(b.groups(rows, (b.UNIT,)).items())
    ]


def monetary(rows, field):
    return b.combine(rows, ("currency",), (field,))


def unit_kpis(rows, *, sales):
    keys = (
        "confirmed_demand_quantity",
        "cohort_fulfilled_quantity",
        "fulfilled_sales_quantity",
    )
    if not sales:
        keys = ("ordered_quantity", "posted_quantity", "received_quantity")
    return b.combine(rows, (b.UNIT,), keys)


def sales_summary(repo):
    detailed = b.sales_products(repo, by_warehouse=True)
    return {
        "items": b.sales(repo),
        "by_category": b.combine(
            detailed,
            ("category_id", b.UNIT, "currency"),
            (
                "gross_fulfilled_sales_value",
                "fulfilled_sales_quantity",
                "confirmed_demand_quantity",
            ),
        ),
        "by_warehouse": b.combine(
            detailed,
            ("warehouse_id", b.UNIT, "currency"),
            (
                "gross_fulfilled_sales_value",
                "fulfilled_sales_quantity",
                "confirmed_demand_quantity",
            ),
        ),
    }


def warehouse_report(repo):
    warehouses = b.warehouses(repo)
    posted = b.sales_products(repo, by_warehouse=True)
    receipts = b.procurement(repo)
    snapshots, _ = repo.snapshot(a.fact_inventory_daily_snapshot, b.STOCK)
    expiring, _ = b.expiry(repo)
    movement, _ = b.movements(repo)
    for warehouse in warehouses:
        identifier = warehouse["warehouse_id"]

        def only(rows):
            return [row for row in rows if row["warehouse_id"] == identifier]

        warehouse.update(
            inventory=b.stock_totals(only(snapshots), (b.UNIT,)),
            expiry=b.expiry_totals(only(expiring)),
            sales=b.combine(
                only(posted),
                (b.UNIT, "currency"),
                (
                    "gross_fulfilled_sales_value",
                    "fulfilled_sales_quantity",
                    "confirmed_demand_quantity",
                    "cohort_fulfilled_quantity",
                ),
            ),
            procurement=b.combine(
                only(receipts),
                (b.UNIT, "currency"),
                (
                    "purchase_receipt_value",
                    "received_quantity",
                ),
            ),
            movement_lines=sum(r["movement_lines"] for r in only(movement)),
            transfer_lines=sum(
                r["movement_lines"]
                for r in only(movement)
                if r["transaction_type"] == "TRANSFER"
            ),
        )
    return warehouses


def items(rows, repo, paginate):
    if not paginate:
        return {"items": rows, "total": len(rows)}
    size = repo.filters.page_size
    offset = (repo.filters.page - 1) * size
    return {
        "items": rows[offset : offset + size],
        "total": len(rows),
        "page": repo.filters.page,
        "page_size": size,
        "total_pages": (len(rows) + size - 1) // size,
    }


def _kpis(repo, sales, inventory, expiry, procurement, supplier, outages):
    sales_units = unit_kpis(sales, sales=True)
    procurement_units = unit_kpis(procurement, sales=False)
    for row in sales_units:
        row["order_fulfillment_rate"] = ratio(
            row["cohort_fulfilled_quantity"], row["confirmed_demand_quantity"]
        )
    for row in procurement_units:
        row["supplier_fill_rate"] = ratio(
            row["posted_quantity"], row["ordered_quantity"]
        )
    supplier_groups = b.groups(supplier, ("supplier_id", b.UNIT))
    return {
        "sales_values": monetary(sales, "gross_fulfilled_sales_value"),
        "receipt_values": monetary(procurement, "purchase_receipt_value"),
        "sales_quantities": sales_units,
        "procurement_quantities": procurement_units,
        "stock": b.stock_totals(inventory, (b.UNIT,)),
        "expiry": b.expiry_totals(expiry),
        "stockouts": outages,
        "coverage": [
            {
                key: row[key]
                for key in (*b.SCOPE, "inventory_coverage_days", "average_daily_demand")
            }
            for row in inventory
        ],
        "delivery": [
            {"supplier_id": key[0], b.UNIT: key[1], "by_product_currency": rows}
            for key, rows in sorted(supplier_groups.items())
        ],
        "snapshot_availability": "available" if inventory else "unavailable",
    }


def executive(repo, *, dashboard=False):
    sales = b.sales(repo)
    inventory, day = b.inventory(repo)
    expiry, _ = b.expiry(repo)
    procurement = b.procurement(repo)
    supplier = b.suppliers(repo)
    outages = b.stockouts(repo)
    data = _kpis(repo, sales, inventory, expiry, procurement, supplier, outages)
    data["inventory_snapshot_date"] = day
    if dashboard:
        limit = repo.config.max_chart_points
        segments = combine_segments(abc(repo), xyz(repo))
        aging = inactivity(repo)
        data = {
            "kpis": data,
            "sales_trend": b.sales(repo, trends=True)[:limit],
            "inventory_distribution": b.stock_totals(
                inventory, ("warehouse_id", b.UNIT)
            )[:limit],
            "expiry_exposure": b.expiry_totals(expiry, ("warehouse_id", b.UNIT))[
                :limit
            ],
            "procurement_trend": b.procurement(repo, trends=True)[:limit],
            "supplier_performance": supplier[:limit],
            "abc_xyz_summary": dict(
                Counter(r["combined_class"] or "unclassified" for r in segments)
            ),
            "stock_inactivity_summary": dict(
                Counter(r["classification"] for r in aging)
            ),
            "series_point_limit": limit,
        }
    return data


def run_report(repo, path, paginate=True):
    if path in {"kpis", "dashboard"}:
        return executive(repo, dashboard=path == "dashboard")
    if path == "sales/summary":
        summary = sales_summary(repo)
        return items(summary.pop("items"), repo, paginate) | summary
    if path == "inventory/summary":
        rows, snapshot = b.inventory(repo)
        batches, batch_day = b.expiry(repo)
        return items(rows, repo, paginate) | {
            "snapshot_date": snapshot,
            "batch_snapshot_date": batch_day,
            "by_warehouse": b.stock_totals(rows, ("warehouse_id", b.UNIT)),
            "by_product": b.stock_totals(rows, ("product_id", b.UNIT)),
            "batches": items(batches, repo, paginate),
        }
    if path in {"expiry/summary", "expiry/calendar"}:
        rows, snapshot = b.expiry(repo, calendar=path.endswith("calendar"))
        data = items(rows, repo, paginate) | {"snapshot_date": snapshot}
        if path.endswith("summary"):
            history = repo.facts(a.fact_batch_expiry_snapshot, b.EXPIRY)
            data.update(
                summary=b.expiry_totals(rows),
                by_product=b.expiry_totals(rows, ("product_id", b.UNIT)),
                by_warehouse=b.expiry_totals(rows, ("warehouse_id", b.UNIT)),
                trends=items(
                    b.expiry_totals(history, ("date", b.UNIT)), repo, paginate
                ),
                expiry_cost_status="unavailable_without_remaining_layer_cost",
            )
        return data
    if path == "stock-movements/summary":
        rows, imbalances = b.movements(repo)
        count = sum(r["movement_lines"] for r in rows)
        return items(rows, repo, paginate) | {
            "transfer_imbalances": items(imbalances, repo, paginate),
            "adjustment_frequency": ratio(
                sum(
                    r["movement_lines"]
                    for r in rows
                    if r["transaction_type"].startswith("ADJUSTMENT")
                ),
                count,
            ),
        }
    functions = {
        "sales/trends": lambda: b.sales(repo, trends=True),
        "sales/products": lambda: b.sales_products(repo),
        "inventory/trends": lambda: b.stock_totals(
            b.stock_history(repo), ("date", *b.SCOPE)
        ),
        "inventory/stockouts": lambda: b.stockouts(repo),
        "procurement/summary": lambda: b.procurement(repo),
        "procurement/trends": lambda: b.procurement(repo, trends=True),
        "suppliers/performance": lambda: b.suppliers(repo),
        "warehouses/performance": lambda: warehouse_report(repo),
        "segmentation/abc": lambda: abc(repo),
        "segmentation/xyz": lambda: xyz(repo),
        "segmentation/abc-xyz": lambda: combine_segments(abc(repo), xyz(repo)),
        "inventory/slow-moving": lambda: inactivity(repo),
        "inventory/dead-stock": lambda: [
            r for r in inactivity(repo) if r["classification"] == "dead_stock_candidate"
        ],
        "statistics": lambda: statistics(repo),
    }
    return items(functions[path](), repo, paginate)


def run_eda(repo, dataset_id: UUID):
    return explore(repo, dataset_id)


def run_chart(repo, chart):
    return {"figure": figure(repo, chart, statistics=statistical_observations)}
