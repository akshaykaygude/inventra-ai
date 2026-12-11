"""Graph contracts exercised against independently labeled fictional cases."""

from time import perf_counter
from uuid import UUID

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from inventra_ai.agentic_ai.config import AgentConfig
from inventra_ai.agentic_ai.contracts.types import (
    EvidenceReference,
    RunRequest,
    ToolResult,
)
from inventra_ai.agentic_ai.graphs.review import Context, build
from inventra_ai.agentic_ai.tools.registry import ToolContext, execute

ACTOR = UUID(int=1)
CITATION = UUID(int=2)


def expiry_fixture(context, name, budget):
    if name == "expiry/calendar":
        return ToolResult(
            tool=name,
            attempt_count=1,
            duration_ms=0,
            evidence=[
                EvidenceReference(
                    id=CITATION,
                    tool=name,
                    kind="analytics",
                    source_type=context.request.source_type,
                    provenance={
                        "structured": {"items": [{"expiry_status": "NEAR_EXPIRY"}]}
                    },
                )
            ],
        )
    return execute(context, name, budget)


def graph_suite():
    saver = InMemorySaver()
    cases = []
    total_calls = 0
    start = perf_counter()

    def run(number, question, source, *, limit=12, executor=execute):
        nonlocal total_calls
        thread = str(UUID(int=number))
        graph_config = {"configurable": {"thread_id": thread}, "recursion_limit": 20}
        context = Context(
            ToolContext(
                None,
                ACTOR,
                RunRequest(question=question, source_type=source),
                AgentConfig(tool_calls=limit),
                "UTC",
                float("inf"),
            ),
            executor,
        )
        state = build(saver).invoke(
            {"run_id": thread, "owner_id": str(ACTOR), "source_type": source},
            graph_config,
            context=context,
        )
        total_calls += state["tool_calls"]
        return state, graph_config, context

    def compare(label, expected, actual):
        cases.append(
            {
                "case": label,
                "expected": expected,
                "actual": actual,
                "passed": expected == actual,
            }
        )

    state, _, _ = run(3, "Review inventory", "SYNTHETIC")
    compare(
        "cross_source_guard",
        [0, ["source_unavailable"] * 2],
        [state["tool_calls"], state["errors"]],
    )
    state, _, _ = run(4, "Daily business review", "SYNTHETIC", limit=1)
    compare("execution_budget", ["FAILED", 0], [state["status"], state["tool_calls"]])
    state, _, _ = run(5, "Review demand forecast", "OPERATIONAL")
    compare(
        "unavailable_operational_forecast",
        ["PARTIAL", 1],
        [state["status"], state["tool_calls"]],
    )
    for number, decision in ((6, "approved"), (7, "rejected")):
        state, graph_config, context = run(
            number,
            "Expiry mitigation",
            "SYNTHETIC",
            executor=expiry_fixture,
        )
        compare(
            f"{decision}_citation",
            [str(CITATION)],
            state["recommendations"][0]["evidence_ids"],
        )
        resumed = build(saver).invoke(
            Command(resume=decision),
            graph_config,
            context=context,
        )
        compare(
            f"{decision}_checkpoint_resume",
            [decision, state["tool_calls"]],
            [resumed["decision"], resumed["tool_calls"]],
        )
    return {
        "scenarios": cases,
        "tool_attempts": total_calls,
        "graph_latency_ms": (perf_counter() - start) * 1000,
    }
