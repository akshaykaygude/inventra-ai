"""Source-scoped adapters for the fixed specialist tool registry."""

import json
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime
from time import monotonic
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from langchain_core.tools import StructuredTool
from langsmith import tracing_context
from pydantic import TypeAdapter
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from inventra_ai.agentic_ai.agents.catalog import SPECIALISTS
from inventra_ai.agentic_ai.config import AgentConfig
from inventra_ai.agentic_ai.contracts.types import (
    EvidenceReference,
    RunRequest,
    ToolResult,
)
from inventra_ai.analytics.services.reporting import wire
from inventra_ai.genai.assistant.business import (
    ANALYTICS,
    PREDICTIONS,
    evidence_for,
    selected,
)
from inventra_ai.genai.config import GenAIConfig
from inventra_ai.genai.contracts.types import Evidence, Payload, Search, Unavailable
from inventra_ai.genai.retrieval.search import retrieve
from inventra_ai.models import ProductBatch, StockMovement, StockTransaction
from inventra_ai.repositories import (
    inventory_report,
    order_reports,
    orders,
    supplier_product,
)
from inventra_ai.schemas.inventory import InventoryFilters, LowStockFilters
from inventra_ai.schemas.purchase_order import PurchaseOrderFilters
from inventra_ai.schemas.stock_transaction import AllocationPreviewRequest
from inventra_ai.schemas.supplier_product import SupplierProductFilters
from inventra_ai.services.catalog import (
    CatalogConflict,
    CatalogNotFound,
    CatalogValidationError,
)
from inventra_ai.services.inventory_allocation import preview

NAMES = frozenset(tool for agent in SPECIALISTS.values() for tool in agent.tools)
BOTH_SOURCES = ANALYTICS | PREDICTIONS | {"knowledge"}


class ToolArguments(Payload):
    """Filters bound by the server from the validated run request."""

    entity_id: UUID | None = None
    warehouse_id: UUID | None = None
    date_from: date | None = None
    date_to: date | None = None


@dataclass(frozen=True)
class ToolContext:
    factory: object
    actor_id: UUID
    request: RunRequest
    config: AgentConfig
    timezone: str
    deadline: float


def manifest(config):
    return [
        {
            "name": name,
            "description": f"Retrieve {name} evidence for the authorized run.",
            "input_schema": ToolArguments.model_json_schema(),
            "output_schema": TypeAdapter(list[Evidence]).json_schema(),
            "source_scopes": ["OPERATIONAL", "SYNTHETIC"]
            if name in BOTH_SOURCES
            else ["OPERATIONAL"],
            "authorization": "active_admin",
            "timeout_seconds": config.tool_timeout_seconds,
            "maximum_response_bytes": config.response_bytes,
            "operational_side_effects": False,
            "records_prediction_audit": name in PREDICTIONS,
        }
        for name in sorted(NAMES)
    ]


def operational_data(session, context, name, today):
    request = context.request
    filters = InventoryFilters(
        product_id=request.entity_id if name != "inventory-batches" else None,
        batch_id=request.entity_id if name == "inventory-batches" else None,
        warehouse_id=request.warehouse_id,
        page_size=12,
        eligible=True if name == "eligible-stock" else None,
    )
    if name in {
        "inventory-balances",
        "inventory-batches",
        "eligible-stock",
        "warehouse-inventory",
        "expiry/calendar",
    }:
        service = (
            inventory_report.expiry_exposure
            if name == "expiry/calendar"
            else (inventory_report.list_balances)
        )
        rows, total = service(session, today, filters)
        if name == "expiry/calendar":
            batch_ids = {row["batch_id"] for row in rows if row["batch_id"]}
            lifecycle = dict(
                session.execute(
                    select(
                        ProductBatch.id,
                        ProductBatch.lifecycle_status,
                    ).where(ProductBatch.id.in_(batch_ids))
                )
                .tuples()
                .all()
            )
            rows = [
                {**row, "lifecycle_status": lifecycle.get(row["batch_id"])}
                for row in rows
            ]
        return {"items": rows, "total": total}
    if name == "low-stock":
        rows, total = inventory_report.low_stock(
            session,
            today,
            LowStockFilters(
                product_id=request.entity_id,
                warehouse_id=request.warehouse_id,
                page_size=12,
            ),
        )
        return {"items": rows, "total": total}
    if name == "suppliers/performance":
        rows, total = order_reports.supplier_performance(
            session,
            PurchaseOrderFilters(
                product_id=request.entity_id,
                warehouse_id=request.warehouse_id,
                date_from=request.date_from,
                date_to=request.date_to,
                page_size=50,
            ),
        )
        return {"items": rows, "total": total}
    if name == "movement-detail":
        subject = request.subjects.anomaly or request.subject
        if subject is None or subject.id is None:
            raise Unavailable("A movement UUID is required")
        movement, txn = StockMovement, StockTransaction
        query = (
            select(
                movement.id,
                movement.product_id,
                movement.batch_id,
                movement.transaction_id,
                movement.quantity,
                movement.quantity_before,
                movement.quantity_after,
                movement.created_at,
                txn.transaction_type,
                txn.transaction_number,
                txn.reference_type,
                txn.reference_number,
            )
            .join(txn, txn.id == movement.transaction_id)
            .where(movement.id == subject.id)
        )
        row = session.execute(query).mappings().first()
        if row is None:
            raise Unavailable("Movement is unavailable")
        return dict(row)
    if request.entity_id is None:
        raise Unavailable("A product UUID is required")
    if name == "supplier-mappings":
        rows, total = supplier_product.list_records(
            session,
            SupplierProductFilters(is_active=True, page_size=12),
            product_id=request.entity_id,
        )
        if total > len(rows):
            raise Unavailable("Too many supplier mappings")
        fields = (
            "id",
            "supplier_id",
            "product_id",
            "purchase_price",
            "currency",
            "minimum_order_quantity",
            "lead_time_days",
            "updated_at",
        )
        return [selected(row, fields) for row in rows if row.supplier.is_active]
    if request.warehouse_id is None:
        raise Unavailable("A warehouse UUID is required")
    if name == "fefo-preview":
        if request.allocation_quantity is None:
            raise Unavailable("An allocation quantity is required")
        return preview(
            session,
            AllocationPreviewRequest(
                product_id=request.entity_id,
                warehouse_id=request.warehouse_id,
                quantity=request.allocation_quantity,
            ),
            today,
        )
    rows, total = order_reports.product_performance(
        session,
        orders.PURCHASE,
        PurchaseOrderFilters(
            product_id=request.entity_id,
            warehouse_id=request.warehouse_id,
            page_size=50,
        ),
    )
    if total > len(rows):
        raise Unavailable("Outstanding quantities exceed evidence bounds")
    return rows


def evidence(context, name):
    request = context.request
    today = datetime.now(ZoneInfo(context.timezone)).date()
    if name == "knowledge":
        if request.knowledge_base_id is None:
            raise Unavailable("A knowledge base UUID is required")
        with context.factory() as session:
            items, _ = retrieve(
                session,
                GenAIConfig(rerank="none"),
                context.actor_id,
                Search(
                    source_type=request.source_type,
                    knowledge_base_id=request.knowledge_base_id,
                    query=request.question[:1000],
                    top_k=3,
                ),
                "keyword",
            )
        # Keep citation metadata and discard retrieved document text.
        return [
            item.model_copy(
                update={
                    "text": "",
                    "metadata": {**item.metadata, "excerpt": item.text[:280]},
                }
            )
            for item in items
        ]
    if request.source_type == "OPERATIONAL" and name in {
        "supplier-mappings",
        "movement-detail",
        "fefo-preview",
        "inbound-stock",
        "inventory-balances",
        "inventory-batches",
        "eligible-stock",
        "warehouse-inventory",
        "low-stock",
        "expiry/calendar",
        "suppliers/performance",
    }:
        with context.factory() as session:
            session.execute(text("SET TRANSACTION READ ONLY"))
            data = operational_data(session, context, name, today)
        return [
            Evidence(
                id=uuid4(),
                kind="business",
                source_type=request.source_type,
                text="",
                metadata={"as_of": today.isoformat(), "structured": wire(data)},
            )
        ]
    chat = request
    if name in PREDICTIONS:
        subject = getattr(request.subjects, name.replace("-", "_"))
        if subject is not None:
            chat = request.model_copy(update={"subject": subject})
    if name in {"purchase-orders", "sales-orders"}:
        chat = request.model_copy(update={"question": "open orders", "entity_id": None})
    item = evidence_for(context.factory, chat, name, context.actor_id, context.timezone)
    return [item.model_copy(update={"text": ""})]


class BoundedSessions:
    """Keep each database call inside a server-side statement timeout."""

    def __init__(self, factory, deadline):
        self.factory = factory
        self.deadline = deadline

    @contextmanager
    def session(self, write=False):
        timeout_ms = int((self.deadline - monotonic()) * 1000)
        if timeout_ms <= 0:
            raise TimeoutError
        with self.factory.begin() if write else self.factory() as session:
            session.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))
            yield session

    def __call__(self):
        return self.session()

    def begin(self):
        return self.session(write=True)


def execute(context: ToolContext, name: str, budget: int) -> ToolResult:
    started = monotonic()
    attempts = 0
    references = []
    error = None
    if name not in NAMES:
        error = "unsupported_tool"
    elif name not in BOTH_SOURCES and context.request.source_type != "OPERATIONAL":
        error = "source_unavailable"
    else:
        deadline = min(context.deadline, started + context.config.tool_timeout_seconds)
        context = replace(context, factory=BoundedSessions(context.factory, deadline))
        args = ToolArguments.model_validate(
            context.request.model_dump(include=set(ToolArguments.model_fields))
        )

        def bound_tool(**provided):
            if ToolArguments.model_validate(provided) != args:
                raise Unavailable("Tool arguments do not match the run scope")
            return evidence(context, name)

        tool = StructuredTool.from_function(
            bound_tool,
            name=name,
            description=f"Retrieve {name} evidence.",
            args_schema=ToolArguments,
        )
        while attempts < min(budget, context.config.retries + 1):
            if monotonic() >= deadline:
                error = "timeout"
                break
            attempts += 1
            try:
                with tracing_context(enabled=False):
                    items = [
                        Evidence.model_validate(item)
                        for item in tool.invoke(args.model_dump())
                    ]
                encoded = json.dumps([item.model_dump(mode="json") for item in items])
                if monotonic() >= deadline:
                    error = "timeout"
                elif not items:
                    error = "missing_evidence"
                elif any(
                    item.source_type != context.request.source_type for item in items
                ):
                    error = "source_mismatch"
                elif len(encoded.encode("utf-8")) > context.config.response_bytes:
                    error = "response_limit"
                else:
                    references = [
                        EvidenceReference(
                            id=item.id,
                            tool=name,
                            kind=item.kind,
                            source_type=item.source_type,
                            provenance=item.metadata,
                        )
                        for item in items
                    ]
                    error = None
                break
            except OperationalError as exc:
                state = getattr(exc.orig, "sqlstate", None)
                error = "timeout" if state == "57014" else "database_unavailable"
                if name in PREDICTIONS or state not in {"40001", "40P01"}:
                    break
            except TimeoutError:
                error = "timeout"
                break
            except (
                CatalogNotFound,
                CatalogConflict,
                CatalogValidationError,
                Unavailable,
                ValueError,
                LookupError,
            ):
                error = "missing_or_inaccessible_evidence"
                break
        else:
            if not attempts:
                error = "tool_budget"
    return ToolResult(
        tool=name,
        attempt_count=attempts,
        duration_ms=int((monotonic() - started) * 1000),
        evidence=references,
        error=error,
    )
