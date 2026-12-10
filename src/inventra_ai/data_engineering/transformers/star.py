"""Transform validated sources into dimensional facts and historical observations."""

from dataclasses import dataclass
from decimal import Decimal
from zoneinfo import ZoneInfo

import pandas as pd

from inventra_ai.data_engineering.contracts.analytics import DIMENSIONS, FACTS
from inventra_ai.data_engineering.extractors.postgresql import RowLimitExceeded
from inventra_ai.services.expiry import classify_expiry

ZERO = Decimal(0)
RESTRICTED = {"QUARANTINE", "DAMAGED", "RETURNS"}
DAILY_SCOPE = ["date", "product_id", "warehouse_id", "unit_of_measure"]


@dataclass
class Transformed:
    tables: dict
    purchases: pd.DataFrame
    coverage_end: object


def _day(stamps, timezone):
    return stamps.map(
        lambda stamp: stamp.astimezone(timezone).date() if stamp is not None else None
    )


def _join(left, right, on, fields, *, how="left"):
    return left.merge(right[[on, *fields]], on=on, how=how, validate="many_to_one")


def _locations(frames):
    bins = frames["storage_bins"].rename(
        columns={"id": "storage_bin_id", "code": "bin_code", "is_active": "bin_active"}
    )
    zones = frames["storage_zones"].rename(
        columns={"id": "zone_id", "is_active": "zone_active"}
    )
    warehouses = frames["warehouses"].rename(
        columns={"id": "warehouse_id", "is_active": "warehouse_active"}
    )
    locations = _join(
        bins, zones, "zone_id", ["warehouse_id", "storage_type", "zone_active"]
    )
    locations = _join(locations, warehouses, "warehouse_id", ["warehouse_active"])
    locations["is_active"] = (
        locations.bin_active.astype(bool)
        & locations.zone_active.astype(bool)
        & locations.warehouse_active.astype(bool)
    )
    return locations


def _movements(frames, locations, timezone, sim):
    rows = frames["stock_movements"].rename(
        columns={
            "inventory_balance_id": "balance_id",
            "movement_direction": "direction",
            "created_at": "movement_timestamp",
        }
    )
    rows = _join(
        rows,
        frames["stock_transactions"].rename(columns={"id": "transaction_id"}),
        "transaction_id",
        ["transaction_type"],
    )
    rows = _join(rows, locations, "storage_bin_id", ["warehouse_id"])
    rows = _join(
        rows,
        frames["products"].rename(columns={"id": "product_id"}),
        "product_id",
        ["unit_of_measure"],
    )
    rows["date"] = _day(rows.movement_timestamp, timezone)
    rows["anomaly_label"] = rows.id.isin(sim.anomalies) if sim else None
    return rows.sort_values(["movement_timestamp", "position", "id"])


def _receipt_facts(frames):
    header = frames["goods_receipts"].rename(
        columns={"id": "goods_receipt_id", "posted_on": "date"}
    )
    order = frames["purchase_orders"].rename(columns={"id": "purchase_order_id"})
    order_item = frames["purchase_order_items"].rename(
        columns={"id": "purchase_order_item_id"}
    )
    rows = _join(
        frames["goods_receipt_items"],
        header,
        "goods_receipt_id",
        ["purchase_order_id", "date"],
    )
    rows = _join(
        rows,
        order,
        "purchase_order_id",
        [
            "supplier_id",
            "warehouse_id",
            "currency",
            "confirmed_on",
            "expected_delivery_date",
        ],
    )
    rows = _join(
        rows,
        order_item,
        "purchase_order_item_id",
        ["unit_of_measure", "unit_purchase_price"],
    )
    rows["lead_time_days"] = pd.Series(
        [
            (day - confirmed).days if confirmed is not None else None
            for day, confirmed in zip(rows.date, rows.confirmed_on, strict=True)
        ],
        dtype=object,
    )
    rows["delivery_delay_days"] = pd.Series(
        [
            (day - expected).days if expected is not None else None
            for day, expected in zip(
                rows.date, rows.expected_delivery_date, strict=True
            )
        ],
        dtype=object,
    )
    return rows.rename(
        columns={
            "received_quantity": "quantity",
            "stock_transaction_id": "transaction_id",
        }
    )


def _dispatch_facts(frames):
    header = frames["sales_dispatches"].rename(
        columns={"id": "sales_dispatch_id", "posted_on": "date"}
    )
    order = frames["sales_orders"].rename(columns={"id": "sales_order_id"})
    item = frames["sales_order_items"].rename(columns={"id": "sales_order_item_id"})
    rows = _join(
        frames["sales_dispatch_items"],
        header,
        "sales_dispatch_id",
        ["sales_order_id", "date"],
    )
    rows = _join(rows, order, "sales_order_id", ["warehouse_id", "currency"])
    rows = _join(
        rows, item, "sales_order_item_id", ["unit_of_measure", "unit_selling_price"]
    )
    return rows.rename(
        columns={
            "dispatched_quantity": "quantity",
            "stock_transaction_id": "transaction_id",
        }
    )


def _coverage(sim, products):
    if not sim:
        return pd.DataFrame(columns=DAILY_SCOPE)
    rows = pd.MultiIndex.from_product(
        [pd.date_range(sim.profile.start, sim.end).date, range(len(sim.scopes))],
        names=["date", "scope"],
    ).to_frame(index=False)
    rows["product_id"] = rows.scope.map(lambda index: sim.scopes[index][0])
    rows["warehouse_id"] = rows.scope.map(lambda index: sim.scopes[index][1])
    rows["unit_of_measure"] = rows.product_id.map(
        products.set_index("id").unit_of_measure
    )
    return rows[DAILY_SCOPE]


def _daily(frames, dispatches, coverage, timezone):
    orders = frames["sales_orders"].rename(columns={"id": "sales_order_id"})
    confirmed = _join(
        frames["sales_order_items"],
        orders,
        "sales_order_id",
        ["confirmed_on", "warehouse_id"],
    )
    confirmed = confirmed.rename(columns={"confirmed_on": "date"})
    confirmed = confirmed[confirmed.date.notna()]
    demand = (
        confirmed.groupby(DAILY_SCOPE, as_index=False)
        .ordered_quantity.sum()
        .rename(columns={"ordered_quantity": "confirmed_demand_quantity"})
    )
    fulfilled = (
        dispatches.groupby(DAILY_SCOPE, as_index=False)
        .quantity.sum()
        .rename(columns={"quantity": "fulfilled_quantity"})
    )
    all_keys = pd.concat(
        [coverage, demand[DAILY_SCOPE], fulfilled[DAILY_SCOPE]], ignore_index=True
    )
    keys = all_keys.drop_duplicates(DAILY_SCOPE)
    rows = keys.merge(demand, on=DAILY_SCOPE, how="left", validate="one_to_one").merge(
        fulfilled,
        on=DAILY_SCOPE,
        how="left",
        validate="one_to_one",
    )
    rows["fulfilled_quantity"] = rows.fulfilled_quantity.fillna(ZERO)
    if not coverage.empty:
        rows["confirmed_demand_quantity"] = rows.confirmed_demand_quantity.fillna(ZERO)
    rows["demand_observed"] = rows.confirmed_demand_quantity.notna()
    return rows


def _history(movements, balances, locations, end, max_rows, quality):
    previous = movements.groupby("balance_id").quantity_after.shift()
    broken = previous.notna() & previous.ne(movements.quantity_before)
    quality.record("ledger.continuity", broken.sum(), ids=movements.loc[broken, "id"])
    beginnings = movements.drop_duplicates("balance_id")
    quality.record(
        "ledger.unknown_opening_history",
        beginnings.quantity_before.ne(0).sum(),
        warning=True,
    )
    last = (
        movements.drop_duplicates("balance_id", keep="last")
        .set_index("balance_id")
        .quantity_after
    )
    expected = balances.id.map(last).fillna(ZERO)
    mismatch = expected.ne(balances.quantity_on_hand)
    quality.record(
        "ledger.current_balance_reconciliation",
        mismatch.sum(),
        ids=balances.loc[mismatch, "id"],
    )
    scope = balances.set_index("id")[["product_id", "batch_id", "storage_bin_id"]]
    same_scope = movements[
        ["balance_id", "product_id", "batch_id", "storage_bin_id"]
    ].merge(
        scope,
        left_on="balance_id",
        right_index=True,
        validate="many_to_one",
    )
    inconsistent = pd.Series(False, index=same_scope.index)
    for field in ("product_id", "batch_id", "storage_bin_id"):
        left, right = same_scope[f"{field}_x"], same_scope[f"{field}_y"]
        inconsistent |= left.fillna("").ne(right.fillna(""))
    quality.record("ledger.balance_identity", inconsistent.sum())
    quality.require_valid()
    location_map = locations.set_index("storage_bin_id").warehouse_id
    closing = movements.drop_duplicates(["balance_id", "date"], keep="last")
    result = []
    count = 0
    for balance_id, rows in closing.groupby("balance_id", sort=False):
        first = rows.date.min()
        span = (end - first).days + 1
        if span <= 0:
            continue
        count += span
        if count > max_rows:
            raise RowLimitExceeded("Inventory history exceeded configured row limit")
        product, batch, bin_id = scope.loc[balance_id]
        quantities = rows.set_index("date").quantity_after
        days = pd.date_range(first, end).date
        result.append(
            pd.DataFrame(
                {
                    "date": days,
                    "product_id": product,
                    "batch_id": batch,
                    "storage_bin_id": bin_id,
                    "warehouse_id": location_map[bin_id],
                    "quantity_on_hand": quantities.reindex(days).ffill().to_numpy(),
                }
            )
        )
    return (
        pd.concat(result, ignore_index=True)
        if result
        else pd.DataFrame(
            columns=[
                "date",
                "product_id",
                "batch_id",
                "storage_bin_id",
                "warehouse_id",
                "quantity_on_hand",
            ]
        )
    )


def _snapshots(history, frames, locations, end, sim):
    products = frames["products"].rename(
        columns={"id": "product_id", "is_active": "product_active"}
    )
    batches = frames["product_batches"].rename(columns={"id": "batch_id"})
    snapshot = _join(
        history,
        products,
        "product_id",
        [
            "unit_of_measure",
            "product_active",
            "requires_expiry_tracking",
        ],
    )
    snapshot = _join(
        snapshot,
        batches,
        "batch_id",
        [
            "manufacturing_date",
            "expiry_date",
            "lifecycle_status",
        ],
    )
    snapshot = _join(
        snapshot, locations, "storage_bin_id", ["storage_type", "is_active"]
    )
    expiry = snapshot.expiry_date.notna() & snapshot.expiry_date.fillna(end).lt(
        snapshot.date
    )
    normal_batch = snapshot.lifecycle_status.eq("ACTIVE") | snapshot.batch_id.isna()
    eligible = (
        snapshot.product_active.astype(bool)
        & snapshot.is_active.astype(bool)
        & ~snapshot.storage_type.isin(RESTRICTED)
        & normal_batch
        & ~expiry
    )
    known = pd.Series(True, index=snapshot.index) if sim else snapshot.date.eq(end)
    snapshot["eligible_quantity"] = snapshot.quantity_on_hand.where(
        eligible, ZERO
    ).where(known)
    snapshot["history_kind"] = (
        "SIMULATED"
        if sim
        else snapshot.date.map(
            lambda day: "CAPTURED" if day == end else "RECONSTRUCTED"
        )
    )
    policies = {
        row.product_id: (row.near_expiry_days, row.critical_expiry_days)
        for row in frames["expiry_policies"].itertuples()
    }
    pairs = snapshot[["product_id", "date", "expiry_date", "requires_expiry_tracking"]]

    def classify(pid, day, expires, tracked):
        if not sim and day != end:
            return None
        if pd.isna(expires) and tracked:
            return None
        near, critical = policies.get(pid, policies.get(None, (90, 30)))
        return classify_expiry(
            None if pd.isna(expires) else expires,
            day,
            requires_tracking=tracked,
            near_days=near,
            critical_days=critical,
        )[0]

    snapshot["expiry_classification"] = [
        classify(*row) for row in pairs.itertuples(index=False, name=None)
    ]
    for field in ("expiry_date", "manufacturing_date", "lifecycle_status"):
        snapshot[field] = snapshot[field].where(known)
    quantities = {
        "quantity_on_hand": "sum",
        "eligible_quantity": lambda series: series.sum(min_count=1),
        "history_kind": "first",
    }
    inventory = snapshot.groupby(DAILY_SCOPE, as_index=False).agg(quantities)
    batch_rows = (
        snapshot[snapshot.batch_id.notna()]
        .groupby(
            [*DAILY_SCOPE, "batch_id"],
            as_index=False,
        )
        .agg(
            quantities
            | {
                field: "first"
                for field in (
                    "manufacturing_date",
                    "expiry_date",
                    "lifecycle_status",
                    "expiry_classification",
                )
            }
        )
    )
    return inventory, batch_rows


def _purchases(frames, receipts, timezone):
    purchase = frames["purchase_orders"].rename(columns={"id": "purchase_order_id"})
    rows = _join(
        frames["purchase_order_items"].rename(columns={"id": "purchase_order_item_id"}),
        purchase,
        "purchase_order_id",
        [
            "supplier_id",
            "warehouse_id",
            "confirmed_on",
            "confirmed_at",
            "expected_delivery_date",
            "currency",
            "status",
        ],
    )
    posted = (
        receipts.groupby("purchase_order_item_id")
        .agg(
            completion_date=("date", "max"),
            actual_lead_time_days=("lead_time_days", "max"),
        )
        .reset_index()
    )
    rows = _join(
        rows,
        posted,
        "purchase_order_item_id",
        ["completion_date", "actual_lead_time_days"],
    )
    events = frames["purchase_order_events"]
    closed = events[events.new_status.eq("CLOSED")].groupby("order_id").created_at.max()
    rows["closed_on"] = _day(rows.purchase_order_id.map(closed).astype(object).where(
        rows.purchase_order_id.map(closed).notna(), None
    ), timezone)
    return rows


def transform(frames, quality, captured_at, timezone_name, max_rows, sim=None):
    timezone = ZoneInfo(timezone_name)
    end = sim.end if sim else captured_at.astimezone(timezone).date()
    locations = _locations(frames)
    movements = _movements(frames, locations, timezone, sim)
    receipts, dispatches = _receipt_facts(frames), _dispatch_facts(frames)
    history = _history(
        movements, frames["inventory_balances"], locations, end, max_rows, quality
    )
    inventory, batch_rows = _snapshots(history, frames, locations, end, sim)
    if sim and sim.profile.days * len(sim.scopes) > max_rows:
        raise RowLimitExceeded("Demand coverage exceeded configured row limit")
    daily = _daily(frames, dispatches, _coverage(sim, frames["products"]), timezone)
    dates = [
        day
        for frame in (movements, receipts, dispatches, daily, inventory)
        for day in (frame.date.min(), frame.date.max())
        if not frame.empty
    ]
    start = min(dates, default=end)
    if (end - start).days > max_rows:
        raise RowLimitExceeded("Date dimension exceeded configured row limit")
    days = pd.date_range(start, max([end, *dates])).date
    date_dimension = pd.DataFrame(
        {
            "date": days,
            "year": [day.year for day in days],
            "month": [day.month for day in days],
            "day_of_week": [day.weekday() for day in days],
            "is_weekend": [day.weekday() >= 5 for day in days],
        }
    )
    values = (
        date_dimension,
        frames["categories"],
        frames["products"],
        frames["suppliers"],
        frames["warehouses"],
        locations.rename(columns={"storage_bin_id": "id"}),
        frames["product_batches"],
        movements,
        receipts,
        dispatches,
        daily,
        inventory,
        batch_rows,
    )
    tables = {}
    for table, frame in zip((*DIMENSIONS, *FACTS), values, strict=True):
        fields = [column.name for column in table.c if column.name != "source_type"]
        tables[table.name] = frame[fields].copy()
    return Transformed(tables, _purchases(frames, receipts, timezone), end)
