"""Deterministic LangGraph orchestration with bounded task waves."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from time import monotonic
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from inventra_ai.agentic_ai.contracts.types import RunRequest, Task, ToolResult
from inventra_ai.agentic_ai.planning.provider import assisted_routes
from inventra_ai.agentic_ai.planning.supervisor import classify, plan
from inventra_ai.agentic_ai.recommendations.rules import recommend
from inventra_ai.agentic_ai.tools.registry import ToolContext, execute
from inventra_ai.genai.assistant.business import FORBIDDEN, resolve_filters
from inventra_ai.genai.contracts.types import Unavailable

GRAPH_VERSION = "1"


class AgentState(TypedDict, total=False):
    run_id: str
    owner_id: str
    source_type: str
    routes: list[str]
    tasks: list[dict]
    results: dict[str, list[dict]]
    recommendations: list[dict]
    status: str
    decision: str
    graph_steps: int
    tool_calls: int
    errors: list[str]
    provider: dict
    memory: dict
    summary: dict


@dataclass(frozen=True)
class Context:
    tools: ToolContext
    executor: Callable[[ToolContext, str, int], ToolResult] = execute


def validate(state: AgentState, runtime: Runtime[Context]):
    tools = runtime.context.tools
    if state["owner_id"] != str(tools.actor_id) or (
        state["source_type"] != tools.request.source_type
    ):
        raise ValueError("Run context mismatch")
    return {"graph_steps": 1, "tool_calls": 0, "results": {}, "errors": []}


def intent(state: AgentState, runtime: Runtime[Context]):
    tools = runtime.context.tools
    if tools.config.mode == "llm_assisted" and not FORBIDDEN.search(
        tools.request.question
    ):
        try:
            routes, provider = assisted_routes(tools.request, tools.config)
        except Unavailable:
            return {
                "routes": [],
                "errors": ["provider_unavailable_or_invalid"],
                "graph_steps": 2,
            }
        return {"routes": list(routes), "provider": provider, "graph_steps": 2}
    return {"routes": list(classify(tools.request)), "graph_steps": 2}


def planning(state: AgentState, runtime: Runtime[Context]):
    tools = runtime.context.tools
    try:
        tasks = plan(tuple(state["routes"]), tools.config, tools.request)
    except ValueError:
        return {"tasks": [], "errors": ["plan_budget"], "graph_steps": 3}
    return {"tasks": [task.model_dump(mode="json") for task in tasks], "graph_steps": 3}


def task_wave(state: AgentState, runtime: Runtime[Context]):
    tools = runtime.context.tools
    tasks = [Task.model_validate(task) for task in state["tasks"]]
    complete = state["results"]
    pending = [task for task in tasks if task.id not in complete]
    ready = [task for task in pending if set(task.dependencies) <= complete.keys()][
        : tools.config.parallel_tasks
    ]
    if not ready or monotonic() >= tools.deadline:
        return {"errors": [*state["errors"], "deadline_or_dependency"]}

    # Reserve one call for every planned tool before allocating retries.
    spare = (
        tools.config.tool_calls
        - state["tool_calls"]
        - sum(len(task.tools) for task in pending)
    )
    budget = {}
    for task in ready:
        for name in task.tools:
            extra = min(max(0, spare), tools.config.retries)
            budget[task.id, name] = 1 + extra
            spare -= extra

    def run_task(task):
        return [
            runtime.context.executor(tools, name, budget[task.id, name]).model_dump(
                mode="json"
            )
            for name in task.tools
        ]

    with ThreadPoolExecutor(max_workers=len(ready)) as pool:
        wave = dict(
            zip((task.id for task in ready), pool.map(run_task, ready), strict=True)
        )
    attempts = sum(
        result["attempt_count"] for batch in wave.values() for result in batch
    )
    return {
        "results": complete | wave,
        "graph_steps": state["graph_steps"] + 1,
        "tool_calls": state["tool_calls"] + attempts,
    }


def next_wave(state: AgentState):
    if state["errors"] or len(state["results"]) == len(state["tasks"]):
        return "aggregate"
    return "task_wave"


def aggregate(state: AgentState):
    failures = [
        result["error"]
        for batch in state["results"].values()
        for result in batch
        if result["error"]
    ]
    return {
        "errors": [*state["errors"], *failures],
        "graph_steps": state["graph_steps"] + 1,
    }


def recommendations(state: AgentState, runtime: Runtime[Context]):
    request = resolve_filters(runtime.context.tools.request)
    evidence = [
        item
        for batch in state["results"].values()
        for result in batch
        for item in result["evidence"]
    ]
    proposed = recommend(
        RunRequest.model_validate(request),
        state["routes"],
        evidence,
        runtime.context.tools.config,
    )
    return {"recommendations": proposed, "graph_steps": state["graph_steps"] + 1}


def safety(state: AgentState):
    available = {
        item["id"]
        for batch in state["results"].values()
        for result in batch
        for item in result["evidence"]
        if item["source_type"] == state["source_type"]
    }
    safe = [
        item
        for item in state["recommendations"]
        if item["evidence_ids"] and set(item["evidence_ids"]) <= available
    ]
    errors = state["errors"].copy()
    if len(safe) != len(state["recommendations"]):
        errors.append("evidence_validation")
    return {
        "recommendations": safe,
        "errors": errors,
        "graph_steps": state["graph_steps"] + 1,
    }


def approval(state: AgentState):
    decision = interrupt({"run_id": state["run_id"], "advisory": True})
    if decision not in {"approved", "rejected", "revision_requested", "expired"}:
        raise ValueError("Invalid approval decision")
    return {"decision": decision, "graph_steps": state["graph_steps"] + 1}


def final(state: AgentState):
    if state["routes"] in (["unsupported"], ["clarification_required"]):
        status = state["routes"][0].upper()
    elif state["errors"] or not state["tasks"]:
        status = "PARTIAL" if state["results"] else "FAILED"
    else:
        status = "COMPLETED"
    summary = {
        task: {
            "available": [result["tool"] for result in batch if result["evidence"]],
            "limited": {
                result["tool"]: result["error"] for result in batch if result["error"]
            },
        }
        for task, batch in state["results"].items()
    }
    return {
        "status": status,
        "summary": summary,
        "graph_steps": state["graph_steps"] + 1,
    }


def build(checkpointer=None):
    graph = StateGraph(AgentState, context_schema=Context)
    for node in (
        validate,
        intent,
        planning,
        task_wave,
        aggregate,
        recommendations,
        safety,
        approval,
        final,
    ):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "validate")
    graph.add_edge("validate", "intent")
    graph.add_edge("intent", "planning")
    graph.add_conditional_edges("planning", next_wave, ["task_wave", "aggregate"])
    graph.add_conditional_edges("task_wave", next_wave, ["task_wave", "aggregate"])
    graph.add_edge("aggregate", "recommendations")
    graph.add_edge("recommendations", "safety")
    graph.add_conditional_edges(
        "safety",
        lambda state: "approval" if state["recommendations"] else "final",
        ["approval", "final"],
    )
    graph.add_edge("approval", "final")
    graph.add_edge("final", END)
    return graph.compile(checkpointer=checkpointer)
