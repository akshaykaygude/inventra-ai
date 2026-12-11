"""Bounded routing and dependency validation."""

import re
from graphlib import CycleError, TopologicalSorter

from inventra_ai.agentic_ai.agents.catalog import SPECIALISTS
from inventra_ai.agentic_ai.config import AgentConfig
from inventra_ai.agentic_ai.contracts.types import RunRequest, Task
from inventra_ai.genai.assistant.business import FORBIDDEN

ROUTES = {
    "inventory_review": {"inventory": ("inventory-balances", "low-stock")},
    "expiry_mitigation": {
        "expiry": ("expiry/calendar", "expiry-risk", "fefo-preview"),
        "inventory": ("inventory-balances",),
        "forecasting": ("demand",),
        "knowledge": ("knowledge",),
    },
    "demand_forecast": {"forecasting": ("demand",)},
    "replenishment": {
        "inventory": ("low-stock", "inventory-balances"),
        "forecasting": ("demand",),
        "procurement": ("reorder-policies", "inbound-stock"),
        "supplier": ("supplier-mappings",),
        "knowledge": ("knowledge",),
    },
    "supplier_selection": {
        "supplier": ("supplier-mappings", "suppliers/performance", "supplier-delay"),
    },
    "anomaly_investigation": {
        "anomaly": (
            "anomaly",
            "stock-movements/summary",
            "inventory-balances",
            "movement-detail",
        ),
        "knowledge": ("knowledge",),
    },
    "analytics_review": {"analytics": ("dashboard",)},
    "knowledge_question": {"knowledge": ("knowledge",)},
    "daily_review": {
        "inventory": ("low-stock",),
        "expiry": ("expiry/calendar",),
        "forecasting": ("demand",),
        "procurement": ("purchase-orders",),
        "supplier": ("suppliers/performance",),
        "anomaly": ("anomaly",),
        "analytics": ("dashboard",),
        "knowledge": ("knowledge",),
    },
}
INTENTS = (
    (r"daily|executive review", "daily_review"),
    (r"replenish|reorder|procurement", "replenishment"),
    (r"expiry|expiring|expired", "expiry_mitigation"),
    (r"forecast", "demand_forecast"),
    (r"supplier", "supplier_selection"),
    (r"anomal", "anomaly_investigation"),
    (r"analytics|sales|kpi", "analytics_review"),
    (r"knowledge|policy|sop|fefo", "knowledge_question"),
    (r"inventory|stock", "inventory_review"),
)


def classify(request: RunRequest) -> tuple[str, ...]:
    if FORBIDDEN.search(request.question):
        return ("unsupported",)
    if request.workflow not in {"auto", "multi_domain"}:
        return (request.workflow,)
    routes = tuple(
        route
        for pattern, route in INTENTS
        if re.search(pattern, request.question, re.I)
    )
    return routes or ("clarification_required",)


def validate_plan(tasks: list[Task], config: AgentConfig) -> None:
    by_id = {task.id: task for task in tasks}
    if (
        len(by_id) != len(tasks)
        or sum(task.budget for task in tasks) > config.tool_calls
    ):
        raise ValueError("Duplicate tasks or tool budget exceeded")
    for task in tasks:
        if task.agent not in config.enabled_agents:
            raise ValueError("Specialist is disabled")
        if not set(task.tools) <= set(SPECIALISTS[task.agent].tools):
            raise ValueError("Tool is outside the specialist allowlist")
        if len(set(task.tools)) != len(task.tools) or len(task.tools) > task.budget:
            raise ValueError("Invalid task tool budget")
        if not set(task.dependencies) <= by_id.keys():
            raise ValueError("Unknown task dependency")
    try:
        tuple(
            TopologicalSorter(
                {task.id: task.dependencies for task in tasks}
            ).static_order()
        )
    except CycleError:
        raise ValueError("Cyclic task dependencies") from None


def plan(
    routes: tuple[str, ...],
    config: AgentConfig,
    request: RunRequest | None = None,
) -> list[Task]:
    tools_by_agent = {}
    for intent in routes:
        for agent, tools in ROUTES.get(intent, {}).items():
            if agent in config.enabled_agents:
                tools_by_agent.setdefault(agent, {}).update(dict.fromkeys(tools))
    if request and request.report:
        for agent in tools_by_agent:
            if request.report in SPECIALISTS[agent].tools:
                tools_by_agent[agent].setdefault(request.report, None)
                break
        else:
            raise ValueError("The report is outside the routed specialist scope")
    tasks = [
        Task(
            id=agent,
            agent=agent,
            objective=SPECIALISTS[agent].description,
            tools=tuple(tools),
            budget=len(tools),
            dependencies=tuple(
                dependency
                for dependency in ("inventory", "forecasting")
                if agent == "procurement" and dependency in tools_by_agent
            ),
        )
        for agent, tools in tools_by_agent.items()
    ]
    validate_plan(tasks, config)
    return tasks
