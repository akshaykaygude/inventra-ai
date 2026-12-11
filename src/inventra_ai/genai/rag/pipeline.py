"""Deterministic orchestration with scoped retrieval and verified excerpts."""

from time import perf_counter
from uuid import uuid4

from sqlalchemy import insert

from inventra_ai.genai.assistant.business import evidence_for, intent, resolve_filters
from inventra_ai.genai.contracts.types import Search, Unavailable, Usage
from inventra_ai.genai.conversations import history
from inventra_ai.genai.monitoring.summary import record, throttle
from inventra_ai.genai.prompts.templates import VERSION, build, validate
from inventra_ai.genai.providers.adapters import generate, token_bound
from inventra_ai.genai.retrieval.search import retrieve
from inventra_ai.genai.vectorstore import tables as t


def generate_claims(config, source, messages, evidence, question):
    usage, model = Usage(), None
    for attempt in range(1 + int(config.regenerate_once)):
        candidate, reported, model = generate(
            config, source, messages, evidence, question
        )
        values = {}
        for name, value in reported.model_dump().items():
            previous = getattr(usage, name)
            values[name] = (
                (previous or 0) + (value or 0)
                if (previous is not None or value is not None)
                else None
            )
        usage = Usage(**values)
        try:
            return validate(candidate, evidence), usage, model, None
        except Unavailable as error:
            correction = (
                " Copy one complete excerpt verbatim or return an empty claims list."
            )
            if (
                attempt
                or not config.regenerate_once
                or sum(token_bound(m["content"]) + 16 for m in messages)
                + token_bound(correction)
                + 512
                > config.context_tokens
            ):
                return [], usage, model, str(error)
            messages = [
                messages[0] | {"content": messages[0]["content"] + correction},
                *messages[1:],
            ]
    raise AssertionError("Generation attempt accounting failed")


def answer(session, factory, config, actor, chat, timezone):
    started = perf_counter()
    source = chat.source_type
    throttle(session, config, actor, source)
    conversation = (
        history.active(session, actor, source, chat.conversation_id)
        if chat.conversation_id
        else history.create(session, actor, source, "Inventory assistant")
    )
    conversation_id = conversation["id"]
    previous = history.prior_questions(
        session, conversation_id, config.history_messages
    )
    details, limitations, validated = {}, [], []
    structured = {}
    status, model, usage, provider = "abstained", None, Usage(), None
    fallback = "I do not have a verified answer from the available evidence."
    try:
        report = intent(chat)
        if report == "help":
            status = "help"
            fallback = (
                "Ask about an authorized document, inventory record, report or "
                "prediction. Include a source and any required identifier or dates."
            )
        else:
            chat = resolve_filters(chat)
            doc_evidence = []
            if chat.knowledge_base_id:
                try:
                    doc_evidence, details = retrieve(
                        session,
                        config,
                        actor,
                        Search(
                            source_type=source,
                            knowledge_base_id=chat.knowledge_base_id,
                            query=chat.question[:1000],
                        ),
                        "hybrid",
                    )
                except Unavailable as error:
                    limitations.append(str(error))
                    details["retrieval_failed"] = True
            if report:
                business = evidence_for(factory, chat, report, actor, timezone)
                structured[str(business.id)] = {
                    "data": business.metadata["structured"],
                    "source_type": source,
                    "reference": {
                        key: val
                        for key, val in business.metadata.items()
                        if key != "structured"
                    },
                }
                evidence = [business, *doc_evidence]
            else:
                evidence = doc_evidence
            messages, evidence = build(
                chat.question, evidence, previous, report, config
            )
            if not evidence:
                raise Unavailable("Insufficient relevant evidence for this question")
            began = perf_counter()
            provider = config.provider
            try:
                validated, usage, model, citation_failure = generate_claims(
                    config, source, messages, evidence, chat.question
                )
            except Unavailable:
                status = "provider_unavailable"
                raise
            finally:
                details["generation_ms"] = (perf_counter() - began) * 1000
            if citation_failure:
                status = "citation_failed"
                raise Unavailable(citation_failure)
            if not validated:
                raise Unavailable("Provider found insufficient evidence to answer")
            status = "answered"
    except Unavailable as error:
        limitations.append(str(error))
    citations = [
        {
            "id": str(entry.id),
            "kind": entry.kind,
            "source_type": source,
            "reference": {
                key: val for key, val in entry.metadata.items() if key != "structured"
            },
            "quotation": claim.quotation,
        }
        for claim, entry in validated
    ]
    details |= {
        "status": status,
        "request_ms": (perf_counter() - started) * 1000,
        "citation_count": len(citations),
        "prompt_version": VERSION,
    }
    run_id = record(session, actor, source, "chat", details, conversation_id)
    for evidence_id in {entry.id for _, entry in validated}:
        entry = next(entry for _, entry in validated if entry.id == evidence_id)
        snapshot = [
            citation for citation in citations if citation["id"] == str(evidence_id)
        ]
        session.execute(
            insert(t.response_citations).values(
                id=uuid4(),
                retrieval_id=run_id,
                evidence_id=evidence_id,
                chunk_id=evidence_id if entry.kind == "document" else None,
                snapshot={"citations": snapshot},
            )
        )
    if provider is not None:
        session.execute(
            insert(t.llm_usage_records).values(
                id=uuid4(),
                retrieval_id=run_id,
                provider=provider,
                model=(model or "")[:160],
                usage=usage.model_dump(),
                latency_ms=details["generation_ms"],
            )
        )
    result = {
        "id": str(run_id),
        "conversation_id": str(conversation_id),
        "source_type": source,
        "status": status,
        "provider": provider,
        "model": model,
        "answer": "\n".join(claim.quotation for claim, _ in validated)
        if validated
        else fallback,
        "citations": citations,
        "structured": structured,
        "advisory": True,
        "limitations": limitations,
        "usage": usage.model_dump(),
        "metrics": details,
    }
    history.persist(session, conversation_id, "user", {"question": chat.question})
    history.persist(session, conversation_id, "assistant", result)
    return result
