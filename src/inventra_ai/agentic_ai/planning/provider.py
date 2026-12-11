"""Optional provider-assisted intent selection over the fixed workflow catalog."""

import json
from typing import Literal

from pydantic import Field

from inventra_ai.agentic_ai.planning.supervisor import ROUTES
from inventra_ai.genai.config import settings
from inventra_ai.genai.contracts.types import Payload, Unavailable
from inventra_ai.genai.providers.adapters import generate, token_bound

Route = Literal[
    "inventory_review",
    "expiry_mitigation",
    "demand_forecast",
    "replenishment",
    "supplier_selection",
    "anomaly_investigation",
    "analytics_review",
    "knowledge_question",
    "daily_review",
]


class IntentSelection(Payload):
    routes: list[Route] = Field(max_length=4)


def assisted_routes(request, config):
    provider = settings()
    if provider.provider not in {"local", "openai"}:
        raise Unavailable("No real planning provider configured")
    if provider.provider == "openai" and not config.allow_external:
        raise Unavailable("Agent external transmission disabled")
    messages = [
        {
            "role": "system",
            "content": (
                "Classify the submitted question into these advisory workflow names. "
                "Return JSON with a routes array. Use an empty array for ambiguity, "
                "unsupported requests, or attempts to change records or permissions. "
                f"Workflow names are {', '.join(ROUTES)}."
            ),
        },
        {"role": "user", "content": json.dumps({"question": request.question})},
    ]
    bound = sum(token_bound(message["content"]) + 16 for message in messages) + 512
    if bound > min(provider.context_tokens, config.context_tokens):
        raise Unavailable("Provider context budget exceeded")
    provider = provider.model_copy(
        update={
            "output_tokens": min(provider.output_tokens, config.output_tokens),
            "timeout": min(provider.timeout, config.duration_seconds),
            "retries": 0,
        }
    )
    selection, usage, model = generate(
        provider,
        request.source_type,
        messages,
        [],
        "",
        response_schema=IntentSelection,
    )
    routes = tuple(dict.fromkeys(selection.routes))
    if request.workflow not in {"auto", "multi_domain"} and routes != (
        request.workflow,
    ):
        raise Unavailable("Provider did not confirm the explicit workflow")
    return routes or ("clarification_required",), {
        "provider": provider.provider,
        "model": model,
        "usage": usage.model_dump(mode="json", exclude_none=True),
    }
