"""Seeded fictional transactions in an isolated in-memory source adapter."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

import numpy as np

from inventra_ai.data_engineering.contracts.sources import SOURCES
from inventra_ai.data_engineering.extractors.postgresql import RowLimitExceeded


@dataclass(frozen=True)
class Profile:
    products: int = 100
    categories: int = 10
    suppliers: int = 20
    warehouses: int = 5
    customers: int = 200
    days: int = 365
    seed: int = 42
    start: date = date(2025, 1, 1)
    demand_scale: float = 1.0
    lead_time_days: int = 6
    shelf_life_days: int = 55

    def __post_init__(self):
        counts = (
            self.products,
            self.categories,
            self.suppliers,
            self.warehouses,
            self.customers,
        )
        if not all(1 <= count <= 10000 for count in counts):
            raise ValueError("Synthetic entity counts must be between 1 and 10000")
        if not 2 <= self.days <= 3650 or not 0 < self.demand_scale <= 100:
            raise ValueError("Invalid simulation duration or demand scale")
        if not 1 <= self.lead_time_days <= 365 or not 2 <= self.shelf_life_days <= 3650:
            raise ValueError("Invalid simulation lead time or shelf life")


FIXTURE = Profile(
    products=5, categories=2, suppliers=2, warehouses=2, customers=8, days=65,
    shelf_life_days=14,
)


def instant(day, hour=0, microsecond=0):
    return datetime.combine(day, time(hour, microsecond=microsecond), UTC)


class Simulation:
    def __init__(self, profile: Profile, max_rows: int):
        self.profile = profile
        self.random = np.random.default_rng(profile.seed)
        self.records = {name: [] for name in SOURCES}
        self._key = uuid5(NAMESPACE_URL, f"inventra-synthetic:{profile.seed}")
        self.customer_ids = [self.key("customer", i) for i in range(profile.customers)]
        self.sales_customers = {}
        self.anomalies = set()
        self.scopes = []
        self.count = 0
        self.max_rows = max_rows
        self.end = profile.start + timedelta(days=profile.days - 1)
        self.captured_at = instant(self.end, 23)

    @property
    def provenance(self):
        return {
            "adapter": "synthetic",
            "label": "SYNTHETIC",
            "profile": asdict(self.profile) | {"start": self.profile.start.isoformat()},
            "observed_through": self.end.isoformat(),
            "fictional_customers": len(self.customer_ids),
            "orders_linked_to_fictional_customers": len(self.sales_customers),
        }

    def key(self, *parts):
        return uuid5(self._key, "/".join(map(str, parts)))

    def add(self, table_name, key, timestamp, **values):
        self.count += 1
        if self.count > self.max_rows:
            raise RowLimitExceeded("Synthetic source exceeded configured row limit")
        spec = SOURCES[table_name]
        row = {
            col: key
            if col == "id"
            else timestamp
            if col in {"created_at", "updated_at"}
            else values[col]
            for col in spec.columns
        }
        self.records[table_name].append(row)
        return row

    def event(self, domain, order_id, previous, current, when, sequence=0):
        self.add(
            f"{domain}_order_events",
            self.key(order_id, sequence),
            when,
            order_id=order_id,
            previous_status=previous,
            new_status=current,
        )

    def movement(
        self, product, bin_id, batch, amount, before, when, kind, token, anomaly=False
    ):
        tx = self.key("transaction", token)
        movement_id = self.key("movement", token)
        balance_id = self.key("balance", product, bin_id, batch)
        after = before + amount
        at = instant(when, 10 if amount > 0 else 15, self.count % 1000000)
        self.add("stock_transactions", tx, at, transaction_type=kind)
        self.add(
            "stock_movements",
            movement_id,
            at,
            transaction_id=tx,
            position=1,
            inventory_balance_id=balance_id,
            product_id=product,
            batch_id=batch,
            storage_bin_id=bin_id,
            movement_direction="IN" if amount > 0 else "OUT",
            quantity=abs(amount),
            quantity_before=before,
            quantity_after=after,
        )
        if anomaly:
            self.anomalies.add(movement_id)
        return tx, after


def _master(sim):
    p = sim.profile
    at = instant(p.start)
    for i in range(p.categories):
        sim.add(
            "categories",
            sim.key("category", i),
            at,
            name=f"Synthetic category {i}",
            is_active=True,
        )
    for i in range(p.suppliers):
        sim.add(
            "suppliers",
            sim.key("supplier", i),
            at,
            code=f"SYN-S-{i}",
            country="IN",
            is_active=True,
        )
    for i in range(p.warehouses):
        warehouse, zone, bin_id = (
            sim.key(kind, i) for kind in ("warehouse", "zone", "bin")
        )
        sim.add(
            "warehouses",
            warehouse,
            at,
            code=f"SYN-W-{i}",
            name=f"Fictional warehouse {i}",
            country="IN",
            is_active=True,
        )
        sim.add(
            "storage_zones",
            zone,
            at,
            warehouse_id=warehouse,
            code=f"SYN-Z-{i}",
            storage_type="GENERAL",
            is_active=True,
        )
        sim.add(
            "storage_bins", bin_id, at, zone_id=zone, code=f"SYN-B-{i}", is_active=True
        )


def _purchase(sim, product, supplier, warehouse, mapping, index, day, deliveries):
    p = sim.profile
    key = sim.key("purchase", index, day)
    line = sim.key(key, "item")
    expected = day + timedelta(days=p.lead_time_days)
    quantity = Decimal(int(sim.random.integers(45, 121)))
    header = sim.add(
        "purchase_orders",
        key,
        instant(day),
        supplier_id=supplier,
        warehouse_id=warehouse,
        currency="INR",
        order_date=day,
        confirmed_at=instant(day, 8),
        confirmed_on=day,
        expected_delivery_date=expected,
        status="CONFIRMED",
    )
    item = sim.add(
        "purchase_order_items",
        line,
        instant(day),
        purchase_order_id=key,
        product_id=product,
        supplier_product_id=mapping,
        ordered_quantity=quantity,
        received_quantity=Decimal(0),
        unit_purchase_price=Decimal("5.25"),
        unit_of_measure="each",
    )
    sim.event("purchase", key, None, "DRAFT", instant(day), 0)
    sim.event("purchase", key, "DRAFT", "CONFIRMED", instant(day, 8), 1)
    actual = max(day, expected + timedelta(days=int(sim.random.integers(-1, 7))))
    first = quantity // 2
    deliveries[actual].append((header, item, first, 1))
    deliveries[actual + timedelta(days=2)].append((header, item, quantity - first, 2))


def _delivery(
    sim, header, item, amount, sequence, day, index, bin_id, mapping, stock, expiries
):
    product = item["product_id"]
    receipt = sim.key(header["id"], "receipt", sequence)
    batch = sim.key(receipt, "batch")
    shelf_life = max(2, sim.profile.shelf_life_days + int(sim.random.integers(-15, 16)))
    expiry = day + timedelta(days=shelf_life)
    expiries[batch] = expiry
    manufacture = day - timedelta(days=2)
    sim.add(
        "product_batches",
        batch,
        instant(day),
        product_id=product,
        supplier_product_id=mapping,
        manufacturing_date=manufacture,
        expiry_date=expiry,
        lifecycle_status="ACTIVE",
    )
    sim.add(
        "batch_lifecycle_events",
        sim.key(batch, "created"),
        instant(day),
        batch_id=batch,
        event_type="CREATED",
        previous_status=None,
        new_status="ACTIVE",
        previous_expiry_date=None,
        corrected_expiry_date=None,
    )
    tx, stock[batch] = sim.movement(
        product, bin_id, batch, amount, Decimal(0), day, "STOCK_IN", receipt
    )
    sim.add(
        "goods_receipts",
        receipt,
        instant(day, 10),
        purchase_order_id=header["id"],
        posted_on=day,
    )
    sim.add(
        "goods_receipt_items",
        sim.key(receipt, "line"),
        instant(day, 10),
        goods_receipt_id=receipt,
        purchase_order_item_id=item["id"],
        product_id=product,
        batch_id=batch,
        storage_bin_id=bin_id,
        received_quantity=amount,
        stock_transaction_id=tx,
    )
    item["received_quantity"] += amount
    after = "RECEIVED" if sequence == 2 else "PARTIALLY_RECEIVED"
    sim.event(
        "purchase",
        header["id"],
        header["status"],
        after,
        instant(day, 10),
        sequence + 1,
    )
    header.update(status=after, updated_at=instant(day, 10))
    if (index == 0 and not sim.anomalies) or (index + sequence) % 17 == 0:
        _, stock[batch] = sim.movement(
            product,
            bin_id,
            batch,
            Decimal(35),
            stock[batch],
            day,
            "ADJUSTMENT_IN",
            sim.key(receipt, "injected"),
            anomaly=True,
        )


def _sale(sim, index, day, demanded, product, warehouse, bin_id, stock, expiries):
    sales_id = sim.key("sales", index, day)
    line_id = sim.key(sales_id, "line")
    sim.sales_customers[sales_id] = sim.customer_ids[
        int(sim.random.integers(len(sim.customer_ids)))
    ]
    remaining = demanded
    postings = []
    for batch in sorted(stock, key=lambda key: (expiries[key], key)):
        if not remaining:
            break
        if expiries[batch] >= day and stock[batch] > 0:
            quantity = min(stock[batch], remaining)
            dispatch = sim.key(sales_id, "dispatch", len(postings))
            tx, stock[batch] = sim.movement(
                product,
                bin_id,
                batch,
                -quantity,
                stock[batch],
                day,
                "STOCK_OUT",
                dispatch,
            )
            postings.append((dispatch, tx, quantity))
            remaining -= quantity
    fulfilled = demanded - remaining
    status = (
        "CONFIRMED"
        if not fulfilled
        else "PARTIALLY_FULFILLED"
        if remaining
        else "FULFILLED"
    )
    sim.add(
        "sales_orders",
        sales_id,
        instant(day, 15),
        warehouse_id=warehouse,
        currency="INR",
        order_date=day,
        confirmed_at=instant(day, 12),
        confirmed_on=day,
        status=status,
    )
    sim.add(
        "sales_order_items",
        line_id,
        instant(day, 15),
        sales_order_id=sales_id,
        product_id=product,
        ordered_quantity=demanded,
        fulfilled_quantity=fulfilled,
        unit_selling_price=Decimal("8.75"),
        unit_of_measure="each",
    )
    sim.event("sales", sales_id, None, "DRAFT", instant(day, 11), 0)
    sim.event("sales", sales_id, "DRAFT", "CONFIRMED", instant(day, 12), 1)
    previous = "CONFIRMED"
    for i, (dispatch, tx, quantity) in enumerate(postings):
        sim.add(
            "sales_dispatches",
            dispatch,
            instant(day, 15),
            sales_order_id=sales_id,
            posted_on=day,
        )
        sim.add(
            "sales_dispatch_items",
            sim.key(dispatch, "line"),
            instant(day, 15),
            sales_dispatch_id=dispatch,
            sales_order_item_id=line_id,
            product_id=product,
            dispatched_quantity=quantity,
            stock_transaction_id=tx,
        )
        current = status if i == len(postings) - 1 else "PARTIALLY_FULFILLED"
        sim.event("sales", sales_id, previous, current, instant(day, 15, i), i + 2)
        previous = current


def generate(profile: Profile, max_rows: int = 1000000) -> Simulation:
    sim = Simulation(profile, max_rows)
    _master(sim)
    at = instant(profile.start)
    for i in range(profile.products):
        product = sim.key("product", i)
        warehouse_index = i % profile.warehouses
        warehouse, bin_id = (
            sim.key(kind, warehouse_index) for kind in ("warehouse", "bin")
        )
        supplier = sim.key("supplier", i % profile.suppliers)
        mapping = sim.key("mapping", i)
        sim.scopes.append((product, warehouse))
        sim.add(
            "products",
            product,
            at,
            category_id=sim.key("category", i % profile.categories),
            sku=f"SYN-P-{i}",
            name=f"Fictional product {i}",
            unit_of_measure="each",
            currency="INR",
            requires_expiry_tracking=True,
            is_active=True,
        )
        sim.add(
            "supplier_products",
            mapping,
            at,
            supplier_id=supplier,
            product_id=product,
            purchase_price=Decimal("5.25"),
            currency="INR",
            lead_time_days=profile.lead_time_days,
            is_active=True,
        )
        deliveries, stock, expiries = defaultdict(list), {}, {}
        for offset in range(profile.days):
            day = profile.start + timedelta(days=offset)
            if offset % 22 == 0:
                _purchase(
                    sim, product, supplier, warehouse, mapping, i, day, deliveries
                )
            for header, item, amount, sequence in deliveries.pop(day, []):
                _delivery(
                    sim,
                    header,
                    item,
                    amount,
                    sequence,
                    day,
                    i,
                    bin_id,
                    mapping,
                    stock,
                    expiries,
                )
            season = 1 + 0.4 * np.sin(2 * np.pi * offset / 365)
            promotion = 2.5 if offset % 51 in (20, 21) else 1
            weekday = 1.25 if day.weekday() < 5 else 0.65
            speed = 0.28 if i % 7 == 0 else 1
            amount = (
                0
                if i % 5 == 0 and offset % 3
                else int(
                    sim.random.poisson(
                        3 * season * promotion * weekday * speed * profile.demand_scale
                    )
                )
            )
            if amount:
                _sale(
                    sim,
                    i,
                    day,
                    Decimal(amount),
                    product,
                    warehouse,
                    bin_id,
                    stock,
                    expiries,
                )
        for batch, amount in stock.items():
            sim.add(
                "inventory_balances",
                sim.key("balance", product, bin_id, batch),
                sim.captured_at,
                product_id=product,
                batch_id=batch,
                storage_bin_id=bin_id,
                quantity_on_hand=amount,
            )
    return sim
