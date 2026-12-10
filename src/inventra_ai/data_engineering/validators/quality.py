"""Source contracts and sanitized data quality reports."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

import pandas as pd
import pandera.pandas as pa
from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, Uuid

from inventra_ai.data_engineering.contracts.sources import SOURCES, source_table


@dataclass
class Quality:
    checks: list[dict] = field(default_factory=list)

    def record(self, name, count, *, warning=False, ids=()):
        self.checks.append(
            {
                "check_name": name,
                "severity": "WARNING" if warning else "CRITICAL",
                "passed": count == 0,
                "affected_rows": int(count),
                "details": {
                    "record_ids": [str(key) for key in ids if isinstance(key, UUID)][
                        :20
                    ]
                },
            }
        )

    def require_valid(self):
        if any(
            not row["passed"] and row["severity"] == "CRITICAL" for row in self.checks
        ):
            raise QualityFailure("CRITICAL_QUALITY_FAILURE")


class QualityFailure(RuntimeError):
    """A publication-blocking, sanitized validation failure."""


def normalize(value, column):
    if value is None:
        if not column.nullable:
            raise ValueError("Missing required value")
        return None
    kind = column.type
    if isinstance(kind, Uuid):
        return UUID(str(value))
    if isinstance(kind, DateTime):
        stamp = datetime.fromisoformat(value) if isinstance(value, str) else value
        if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
            raise ValueError("Offset-aware timestamp required")
        return stamp.astimezone(UTC)
    if isinstance(kind, Date):
        if isinstance(value, str):
            return date.fromisoformat(value)
        if type(value) is not date:
            raise ValueError("Calendar date required")
        return value
    if isinstance(kind, Numeric):
        if isinstance(value, (bool, float)) or not isinstance(
            value, (str, int, Decimal)
        ):
            raise ValueError("Exact decimal required")
        number = Decimal(value)
        if not number.is_finite() or number != number.quantize(
            Decimal(1).scaleb(-kind.scale)
        ):
            raise ValueError("Invalid decimal precision")
        if abs(number) >= Decimal(10) ** (kind.precision - kind.scale):
            raise ValueError("Decimal exceeds source precision")
        return number
    if isinstance(kind, Boolean):
        if type(value) is not bool:
            raise ValueError("Boolean required")
        return value
    if isinstance(kind, Integer):
        if type(value) is not int:
            raise ValueError("Integer required")
        return value
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("Nonblank string required")
    return value.strip()


def clean(records, quality: Quality):
    output = {}
    for name, spec in SOURCES.items():
        table = source_table(name)
        rows = records[name]
        bad_columns = sum(set(row) != set(spec.columns) for row in rows)
        quality.record(f"{name}.required_columns", bad_columns)
        if bad_columns:
            continue
        frame = pd.DataFrame(rows, columns=spec.columns, dtype=object)
        rejected = set()
        for key in spec.columns:

            def convert(value, column=table.c[key]):
                try:
                    return normalize(value, column), False
                except (ValueError, TypeError, InvalidOperation):
                    return None, True

            values = frame[key].map(convert)
            frame[key] = pd.Series(
                [result[0] for result in values],
                index=frame.index,
                dtype=object,
            )
            rejected.update(
                values.index[values.map(lambda result: result[1]).astype(bool)]
            )
        quality.record(
            f"{name}.types",
            len(rejected),
            ids=frame.loc[sorted(rejected), "id"].tolist(),
        )
        schema = pa.DataFrameSchema(
            {
                key: pa.Column(nullable=table.c[key].nullable, unique=key == "id")
                for key in spec.columns
            },
            strict=True,
        )
        try:
            schema.validate(frame, lazy=True)
        except pa.errors.SchemaErrors as error:
            quality.record(f"{name}.schema", len(error.failure_cases))
        else:
            quality.record(f"{name}.schema", 0)
        output[name] = frame
    quality.require_valid()
    return output


def references(frames, quality):
    for name, frame in frames.items():
        for fk in source_table(name).foreign_key_constraints:
            local = [item.parent.name for item in fk.elements]
            target = fk.referred_table.name
            remote = [item.column.name for item in fk.elements]
            if target not in frames or not set(local) <= set(frame):
                continue
            if not set(remote) <= set(frames[target]):
                continue
            left = frame[local].dropna()
            parent = set(frames[target][remote].itertuples(index=False, name=None))
            missing = sum(
                key not in parent for key in left.itertuples(index=False, name=None)
            )
            quality.record(f"{name}.{fk.name}", missing)


def _rules(frames, quality):
    movement = frames["stock_movements"]
    signed = movement.quantity.where(
        movement.movement_direction.eq("IN"), -movement.quantity
    )
    invalid = (
        ~movement.movement_direction.isin({"IN", "OUT"})
        | movement.quantity.le(0)
        | movement.quantity_before.lt(0)
        | movement.quantity_after.lt(0)
        | movement.quantity_before.add(signed).ne(movement.quantity_after)
    )
    quality.record(
        "stock_movement.arithmetic", invalid.sum(), ids=movement.loc[invalid, "id"]
    )
    quality.record(
        "stock_movement.transaction_position",
        movement.duplicated(
            ["transaction_id", "position"],
            keep=False,
        ).sum(),
    )
    quality.record(
        "inventory.nonnegative",
        frames["inventory_balances"].quantity_on_hand.lt(0).sum(),
    )
    batch = frames["product_batches"]
    dates = batch.dropna(subset=["manufacturing_date", "expiry_date"])
    quality.record(
        "batch.date_order", dates.manufacturing_date.gt(dates.expiry_date).sum()
    )
    units = {
        "each",
        "box",
        "pack",
        "strip",
        "bottle",
        "vial",
        "tablet",
        "capsule",
        "g",
        "kg",
        "ml",
        "l",
    }
    currencies = {"INR", "USD", "EUR", "GBP"}
    for name, frame in frames.items():
        if "unit_of_measure" in frame:
            quality.record(f"{name}.units", (~frame.unit_of_measure.isin(units)).sum())
        if "currency" in frame:
            quality.record(f"{name}.currency", (~frame.currency.isin(currencies)).sum())
    for label, source, detail, key, qty, counter, direction, kind in (
        (
            "receipt",
            "goods_receipt_items",
            "purchase_order_items",
            "purchase_order_item_id",
            "received_quantity",
            "received_quantity",
            "IN",
            "STOCK_IN",
        ),
        (
            "dispatch",
            "sales_dispatch_items",
            "sales_order_items",
            "sales_order_item_id",
            "dispatched_quantity",
            "fulfilled_quantity",
            "OUT",
            "STOCK_OUT",
        ),
    ):
        lines, orders = frames[source], frames[detail]
        sums = movement.groupby(
            ["transaction_id", "product_id", "movement_direction"]
        ).quantity.sum()
        kinds = frames["stock_transactions"].set_index("id").transaction_type
        invalid_count = sum(
            amount <= 0
            or sums.get((tx, pid, direction)) != amount
            or kinds.get(tx) != kind
            for tx, pid, amount in lines[
                ["stock_transaction_id", "product_id", qty]
            ].itertuples(index=False, name=None)
        )
        quality.record(f"{label}.stock_consistency", invalid_count)
        totals = lines.groupby(key)[qty].sum()
        posted = orders.id.map(totals).fillna(Decimal(0))
        quality.record(
            f"{label}.order_reconciliation",
            (
                posted.ne(orders[counter])
                | orders.ordered_quantity.le(0)
                | orders[counter].gt(orders.ordered_quantity)
            ).sum(),
        )
        quality.record(
            f"{label}.transaction_unique", lines.stock_transaction_id.duplicated().sum()
        )
        price = "unit_purchase_price" if label == "receipt" else "unit_selling_price"
        quality.record(f"{label}.nonnegative_price", orders[price].lt(0).sum())


def validate_source(frames, quality):
    references(frames, quality)
    _rules(frames, quality)
    quality.require_valid()
