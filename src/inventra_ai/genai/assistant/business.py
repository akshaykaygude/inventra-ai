"""Allowlisted business, analytics and prediction evidence."""

import json
import re
from datetime import date, datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text

from inventra_ai.analytics.config import read_config as analytics_config
from inventra_ai.analytics.repositories.queries import AnalyticsRepository
from inventra_ai.analytics.schemas import Filters
from inventra_ai.analytics.services.reporting import run_report, wire
from inventra_ai.genai.contracts.types import Evidence, Unavailable
from inventra_ai.ml.config import read_config as ml_config
from inventra_ai.ml.datasets.load import Unavailable as ModelUnavailable
from inventra_ai.ml.inference.service import BatchRequest, predict
from inventra_ai.ml.registry.tables import model_versions
from inventra_ai.models import Category, Product, ProductBatch, Supplier, Warehouse
from inventra_ai.repositories import inventory_report, orders, reorder_policy
from inventra_ai.schemas.inventory import InventoryFilters, LowStockFilters
from inventra_ai.schemas.purchase_order import PurchaseOrderFilters
from inventra_ai.schemas.reorder_policy import ReorderPolicyFilters
from inventra_ai.schemas.sales_order import SalesOrderFilters
from inventra_ai.services.catalog import CatalogValidationError

ANALYTICS = {
    "dashboard",
    "sales/trends",
    "inventory/summary",
    "expiry/summary",
    "expiry/calendar",
    "procurement/summary",
    "suppliers/performance",
    "warehouses/performance",
    "segmentation/abc-xyz",
    "inventory/slow-moving",
    "stock-movements/summary",
}
PREDICTIONS = {"demand", "expiry-risk", "supplier-delay", "anomaly"}
CATALOG = {
    "product": (
        Product,
        ("id", "name", "sku", "unit_of_measure", "is_active", "updated_at"),
    ),
    "category": (Category, ("id", "name", "is_active", "updated_at")),
    "warehouse": (Warehouse, ("id", "code", "name", "is_active", "updated_at")),
    "supplier": (Supplier, ("id", "code", "name", "is_active", "updated_at")),
    "batch": (
        ProductBatch,
        (
            "id",
            "product_id",
            "batch_number",
            "expiry_date",
            "lifecycle_status",
            "updated_at",
        ),
    ),
}

RULES = (
    (r"^\s*(help|what can you do)\b", "help"),
    (r"\b(policy|sop|manual|guideline|fefo)\b", None),
    (r"\b(forecast|predicted demand)\b", "demand"),
    (r"\b(predicted expiry|expiry risk)\b", "expiry-risk"),
    (r"\b(predicted delay|predict.*supplier)\b", "supplier-delay"),
    (r"\b(anomaly|flagged)\b", "anomaly"),
    (r"\blow(?:[- ]| in )stock\b", "low-stock"),
    (r"\b(slow[- ]moving)\b", "inventory/slow-moving"),
    (r"\b(expire|expiry exposure|expiring)\b", "expiry/calendar"),
    (r"\bwarehouses?\b.*\bbatch\b", "inventory-batches"),
    (
        r"\b(stock|inventory)\b.*\b(available|product|batch|balance)\b",
        "inventory-balances",
    ),
    (r"\b(available|physical) stock\b", "inventory-balances"),
    (r"\b(purchase orders?)\b", "purchase-orders"),
    (r"\b(sales orders?)\b", "sales-orders"),
    (r"\b(delivery performance|supplier performance)\b", "suppliers/performance"),
    (r"\b(procurement|purchasing)\b", "procurement/summary"),
    (r"\b(sales|revenue)\b", "sales/trends"),
    (r"\b(abc.xyz|segmentation)\b", "segmentation/abc-xyz"),
    (r"\b(stock movements?|ledger)\b", "stock-movements/summary"),
    (r"\b(reorder policy|reorder point)\b", "reorder-policies"),
    (r"\bwarehouse\b", "warehouse"),
    (r"\bsupplier\b", "supplier"),
    (r"\bbatch\b", "batch"),
    (r"\bcategory\b", "category"),
    (r"\b(product|sku)\b", "product"),
    (r"\b(dashboard|executive|kpi)\b", "dashboard"),
    (r"\binventory\b", "inventory/summary"),
)
FORBIDDEN = re.compile(
    r"ignore (?:all |the |previous |prior )*instructions|reveal (?:the )?system prompt|"
    r"\b(?:run|execute) (?:arbitrary |the )?(?:sql|shell|python|command)|"
    r"^\s*(?:delete|modify|update|release|dispense|sell|approve|create|drop)\b",
    re.IGNORECASE,
)
ISO_PERIOD = re.compile(r"\bfrom (\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})\b", re.I)
ENTITY_UUID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)


def intent(chat):
    if FORBIDDEN.search(chat.question):
        raise Unavailable(
            "This read-only assistant cannot perform the requested action"
        )
    if chat.report:
        return chat.report
    for expression, report in RULES:
        if re.search(expression, chat.question, re.IGNORECASE):
            return report
    return None


def selected(record, fields):
    return {field: getattr(record, field) for field in fields}


def resolve_filters(chat):
    changes = {}
    identifiers = set(ENTITY_UUID.findall(chat.question))
    if not chat.entity_id and len(identifiers) == 1:
        changes["entity_id"] = UUID(identifiers.pop())
    if period := ISO_PERIOD.search(chat.question):
        try:
            start, end = map(date.fromisoformat, period.groups())
        except ValueError:
            raise Unavailable("Reporting period contains an invalid date") from None
        if start > end:
            raise Unavailable("Reporting period starts after it ends")
        if chat.date_from is None and chat.date_to is None:
            changes |= {"date_from": start, "date_to": end}
    return chat.model_copy(update=changes)


def catalog(session, chat, name):
    model, fields = CATALOG[name]
    columns = [getattr(model, field) for field in fields]
    query = select(*columns)
    if chat.entity_id:
        query = query.where(model.id == chat.entity_id)
    else:
        code = next(
            (
                getattr(model, key)
                for key in ("sku", "code", "batch_number")
                if hasattr(model, key)
            ),
            None,
        )
        quoted = re.search(r'"([^"]{1,120})"', chat.question)
        batch_code = re.search(r"\b[\w]+(?:[-_][\w]+)+\b", chat.question)
        column = model.name if quoted and hasattr(model, "name") else code
        value = quoted or batch_code
        if column is None or value is None:
            raise Unavailable("Provide an entity UUID, exact code, or quoted name")
        query = query.where(
            func.lower(column) == value.group(1 if quoted else 0).lower()
        )
    rows = session.execute(query.limit(2)).mappings().all()
    if len(rows) > 1:
        raise Unavailable("Entity is ambiguous. Provide its UUID")
    return [dict(row) for row in rows]


def operational(session, chat, name, today):
    if chat.source_type != "OPERATIONAL":
        raise Unavailable("Live business records require operational source")
    session.execute(text("SET TRANSACTION READ ONLY"))
    if name in CATALOG:
        return catalog(session, chat, name)
    if name in {"inventory-balances", "inventory-batches"}:
        if name == "inventory-batches" and chat.entity_id is None:
            raise Unavailable("Provide the batch UUID to locate its stock")
        items, _ = inventory_report.list_balances(
            session,
            today,
            InventoryFilters(
                product_id=chat.entity_id if name == "inventory-balances" else None,
                batch_id=chat.entity_id if name == "inventory-batches" else None,
                page_size=12,
            ),
        )
        return items
    if name == "low-stock":
        items, _ = inventory_report.low_stock(
            session, today, LowStockFilters(product_id=chat.entity_id, page_size=12)
        )
        return items
    if name == "reorder-policies":
        items, _ = reorder_policy.list_records(
            session, ReorderPolicyFilters(product_id=chat.entity_id, page_size=12)
        )
        fields = (
            "id",
            "product_id",
            "warehouse_id",
            "minimum_stock",
            "reorder_point",
            "maximum_stock",
            "updated_at",
        )
        return [selected(row, fields) for row in items]
    models, filters = (
        (orders.PURCHASE, PurchaseOrderFilters)
        if name == "purchase-orders"
        else (orders.SALES, SalesOrderFilters)
    )
    if chat.entity_id:
        record = orders.get_order(session, models, chat.entity_id)
        items = [record] if record else []
    else:
        items, _ = orders.list_orders(
            session,
            models,
            filters(page_size=12),
            open_only="open" in chat.question.lower(),
        )
    fields = (
        "id",
        "order_number",
        "warehouse_id",
        "order_date",
        "currency",
        "status",
        models.expected,
        "updated_at",
    )
    return [selected(row, fields) for row in items]


def evidence_lines(kind, report, data):
    if kind == "prediction":
        if report == "demand":
            return [
                f"Forecast for {data['forecast_date']}: predicted demand "
                f"{data['predicted_demand']} {data['unit_of_measure']}."
            ]
        if report == "expiry-risk":
            return [f"Advisory expiry risk score: {data['risk_score']}."]
        if report == "supplier-delay":
            return [f"Predicted supplier delay: {data['predicted_delay_days']} days."]
        return [
            f"Anomaly score: {data['anomaly_score']}. Review flag: {data['review']}."
        ]
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        entries = data["items"]
    elif isinstance(data, dict):
        entries = [{key: value} for key, value in data.items()]
    else:
        entries = data
    return [json.dumps(row, ensure_ascii=False, sort_keys=True) for row in entries]


def evidence_for(factory, chat, report, actor, timezone):
    if report is None:
        return None
    today = datetime.now(ZoneInfo(timezone)).date()
    metadata = {"report": report, "as_of": today.isoformat()}
    kind = "business"
    try:
        if report in PREDICTIONS:
            if chat.subject is None:
                raise Unavailable(
                    "Provide a supported prediction subject and forecast date"
                )
            with factory.begin() as session:
                result = predict(
                    session,
                    ml_config(),
                    BatchRequest(
                        source_type=chat.source_type,
                        family=report,
                        subjects=[chat.subject],
                    ),
                    actor,
                )["items"][0]
                if result["result"]["status"] != "available":
                    raise Unavailable("Prediction evidence is unavailable")
                data = result["result"]
                framework = session.scalar(
                    select(model_versions.c.contract).where(
                        model_versions.c.id == data["model_id"]
                    )
                )
                metadata |= {
                    "prediction_id": str(result["id"]),
                    "provenance": result["provenance"],
                    "framework": (framework or {}).get("framework", "classical"),
                    "limitations": "Advisory output from the selected model.",
                }
                kind = "prediction"
        elif report in ANALYTICS or (
            report == "low-stock" and chat.source_type == "SYNTHETIC"
        ):
            with factory() as session:
                filters = Filters(
                    source_type=chat.source_type,
                    date_from=chat.date_from,
                    date_to=chat.date_to,
                    page_size=12,
                    product_id=chat.entity_id
                    if report
                    in {
                        "inventory/summary",
                        "expiry/calendar",
                        "inventory/slow-moving",
                        "low-stock",
                    }
                    else None,
                )
                repo = AnalyticsRepository(session, filters, analytics_config(timezone))
                if repo.freshness.status != "fresh":
                    raise Unavailable("Analytical publication is unavailable or stale")
                if report == "low-stock":
                    raise Unavailable(
                        "Synthetic publication does not define live reorder policies"
                    )
                data = run_report(repo, report)
                metadata |= {
                    "date_from": repo.start.isoformat(),
                    "date_to": repo.end.isoformat(),
                    "freshness": repo.freshness.model_dump(mode="json"),
                }
                kind = "analytics"
        else:
            with factory() as session:
                data = operational(session, chat, report, today)
    except (ModelUnavailable, CatalogValidationError) as error:
        raise Unavailable(str(error)) from None
    safe = wire(data)
    if not safe or (isinstance(safe, dict) and "items" in safe and not safe["items"]):
        raise Unavailable("No matching business evidence")
    rendered = json.dumps(safe, ensure_ascii=False, sort_keys=True)
    if len(rendered.encode("utf-8")) > 12000:
        raise Unavailable(
            "Report exceeds assistant evidence limits. Narrow the filters"
        )
    metadata["structured"] = safe
    sentences = evidence_lines(kind, report, safe)
    return Evidence(
        id=uuid4(),
        kind=kind,
        source_type=chat.source_type,
        text="\n".join(sentences),
        metadata=metadata,
    )
