"""Value, demand variability, and inactivity segmentation."""

from collections import defaultdict
from decimal import Decimal
from itertools import groupby
from statistics import mean, pstdev

from inventra_ai.analytics.metrics import ratio
from inventra_ai.analytics.services.business import SCOPE, UNIT, demand_history, groups
from inventra_ai.data_engineering.contracts import analytics as a


def classify_abc(rows, config):
    result = []
    for (currency,), values in sorted(groups(rows, ("currency",)).items()):
        values = sorted(
            values,
            key=lambda row: (
                row["value"] is None,
                -(row["value"] or 0),
                row["product_id"],
            ),
        )
        total = sum(row["value"] for row in values if row["value"] is not None)
        cumulative = Decimal(0)
        rank = 1
        for value, tied in groupby(values, key=lambda row: row["value"]):
            tied = list(tied)
            classification = None
            if value is not None and total > 0:
                if value == 0:
                    classification = "C"
                elif cumulative < config.abc_a * total:
                    classification = "A"
                elif cumulative < config.abc_b * total:
                    classification = "B"
                else:
                    classification = "C"
                cumulative += value * len(tied)
            for row in tied:
                result.append(
                    row
                    | {
                        "currency": currency,
                        "abc_class": classification,
                        "abc_reason": "missing_value"
                        if value is None
                        else "zero_total"
                        if not total
                        else None,
                        "value_contribution": ratio(value, total),
                        "cumulative_contribution": ratio(cumulative, total)
                        if value is not None
                        else None,
                        "rank": rank if value is not None else None,
                    }
                )
            rank += len(tied)
    return result


def abc(repo):
    table = (
        a.fact_sales_dispatches
        if repo.filters.basis == "sales"
        else a.fact_purchase_receipts
    )
    rows = repo.values(table, ("product_id", "currency"))
    products = {row["id"]: row["name"] for row in repo.products()}
    result = classify_abc(rows, repo.config)
    known = {row["product_id"] for row in result}
    for row in result:
        row["product_name"] = products[row["product_id"]]
    result.extend(
        {
            "product_id": product,
            "product_name": name,
            "currency": repo.filters.currency,
            "abc_class": None,
            "abc_reason": "no_posted_value",
            "value": None,
            "value_contribution": None,
            "cumulative_contribution": None,
            "rank": None,
        }
        for product, name in sorted(products.items())
        if product not in known
    )
    return result


def classify_xyz(values, config):
    observed = [value for value in values if value is not None]
    result = {
        "observed_days": len(observed),
        "demand_cv": None,
        "xyz_class": None,
        "xyz_reason": "insufficient_history",
    }
    if len(observed) < config.min_samples:
        return result
    average = mean(observed)
    if average == 0:
        return result | {"xyz_reason": "zero_mean"}
    cv = float(pstdev(observed)) / float(average)
    classification = "X" if cv <= config.xyz_x else "Y" if cv <= config.xyz_y else "Z"
    return result | {"xyz_class": classification, "xyz_reason": None, "demand_cv": cv}


def xyz(repo):
    demand = groups(demand_history(repo), ("product_id", UNIT))
    result = []
    for product in repo.products():
        product_key = product["id"]
        product_groups = {
            key[1]: rows for key, rows in demand.items() if key[0] == product_key
        }
        for unit, rows in sorted(product_groups.items()) or [(None, [])]:
            scopes = {r["warehouse_id"] for r in rows}
            daily = []
            for group in groups(rows, ("date",)).values():
                if len(group) == len(scopes) and all(
                    r["demand_observed"] for r in group
                ):
                    daily.append(sum(r["confirmed_demand_quantity"] for r in group))
            result.append(
                {
                    "product_id": product_key,
                    "product_name": product["name"],
                    UNIT: unit,
                    "window_days": (repo.end - repo.start).days + 1,
                }
                | classify_xyz(daily, repo.config)
            )
    return result


def combine_segments(abc_rows, xyz_rows):
    variability = defaultdict(list)
    for row in xyz_rows:
        variability[row["product_id"]].append(row)
    result = []
    for value in abc_rows:
        for demand in variability.get(value["product_id"], [{}]):
            left, right = value["abc_class"], demand.get("xyz_class")
            result.append(
                value
                | demand
                | {
                    "combined_class": left + right if left and right else None,
                    "rule_based_suggestion": (
                        "Review coverage frequently"
                        if left == "A" and right == "Z"
                        else "Review using standard replenishment cadence"
                        if left and right
                        else "Review data coverage before interpreting the segment"
                    ),
                }
            )
    return result


def inactivity(repo):
    stock, snapshot_day = repo.snapshot(
        a.fact_inventory_daily_snapshot,
        (
            *SCOPE,
            "quantity_on_hand",
            "eligible_quantity",
        ),
    )
    if snapshot_day is None:
        return []
    demand = groups(demand_history(repo), SCOPE)
    products = {r["id"]: r for r in repo.products()}
    result = []
    for row in stock:
        physical = row["quantity_on_hand"]
        if physical <= 0:
            continue
        historic = [
            r
            for r in demand.get(tuple(row[k] for k in SCOPE), [])
            if r["date"] <= snapshot_day and r["demand_observed"]
        ]
        observations = {r["date"]: r["confirmed_demand_quantity"] for r in historic}
        last = max((d for d, q in observations.items() if q > 0), default=None)
        days = (snapshot_day - last).days if last else None
        consecutive = 0
        for observed_day in sorted(observations, reverse=True):
            if (snapshot_day - observed_day).days != consecutive or observations[
                observed_day
            ] > 0:
                break
            consecutive += 1
        product = products[row["product_id"]]
        introduced = product["created_at"].astimezone(repo.zone).date()
        age = (snapshot_day - introduced).days
        if row["eligible_quantity"] == 0:
            label = "blocked_or_expired"
        elif age < repo.config.slow_days:
            label = "new_product"
        elif consecutive >= repo.config.dead_days:
            label = "dead_stock_candidate"
        elif consecutive >= repo.config.slow_days:
            label = "slow_moving"
        elif not observations:
            label = "demand_unavailable"
        elif days is not None and days < repo.config.slow_days:
            label = "recent_demand"
        else:
            label = "insufficient_history"
        result.append(
            row
            | {
                "product_name": product["name"],
                "snapshot_date": snapshot_day,
                "introduced_on": introduced,
                "last_observed_demand_date": last,
                "days_since_last_qualifying_demand": days,
                "observed_days": len(observations),
                "consecutive_observed_zero_days": consecutive,
                "classification": label,
            }
        )
    return result
