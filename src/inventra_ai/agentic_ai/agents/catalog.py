"""Specialists and their read-only evidence allowlists."""

from dataclasses import dataclass

from inventra_ai.agentic_ai.config import AgentName


@dataclass(frozen=True)
class Specialist:
    description: str
    tools: tuple[str, ...]


SPECIALISTS: dict[AgentName, Specialist] = {
    "inventory": Specialist(
        "Review eligible, blocked and physical stock.",
        (
            "product",
            "inventory-balances",
            "eligible-stock",
            "warehouse-inventory",
            "low-stock",
            "reorder-policies",
        ),
    ),
    "expiry": Specialist(
        "Review batch expiry and allocation eligibility.",
        (
            "expiry/calendar",
            "inventory-batches",
            "expiry-risk",
            "fefo-preview",
        ),
    ),
    "forecasting": Specialist("Retrieve available demand forecasts.", ("demand",)),
    "procurement": Specialist(
        "Review stock policy and outstanding inbound stock.",
        (
            "low-stock",
            "reorder-policies",
            "purchase-orders",
            "inbound-stock",
        ),
    ),
    "supplier": Specialist(
        "Compare current supplier evidence.",
        (
            "suppliers/performance",
            "supplier-mappings",
            "supplier-delay",
        ),
    ),
    "anomaly": Specialist(
        "Investigate model flags and related movements.",
        (
            "anomaly",
            "stock-movements/summary",
            "movement-detail",
            "inventory-balances",
        ),
    ),
    "analytics": Specialist(
        "Review published business reports.",
        (
            "dashboard",
            "sales/trends",
            "inventory/summary",
            "procurement/summary",
            "warehouses/performance",
            "segmentation/abc-xyz",
            "inventory/slow-moving",
            "sales-orders",
        ),
    ),
    "knowledge": Specialist("Retrieve source-scoped policy citations.", ("knowledge",)),
}
