"""Lazy, bounded provider dispatch with explicit scope and budget gates."""

import importlib.util
import re
from functools import lru_cache
from pathlib import Path

from inventra_ai.genai.contracts.types import Claim, Generated, Unavailable, Usage

WORDS = re.compile(r"[\w-]+", re.UNICODE)


def terms(text):
    return {token.casefold() for token in WORDS.findall(text) if len(token) > 1}


def token_bound(text):
    return len(text.encode("utf-8"))


def cloud_client(config, source, input_tokens, *, embedding=False):
    if not config.allow_external or (
        source == "OPERATIONAL" and not config.allow_operational_external
    ):
        raise Unavailable("External transmission is disabled for this source")
    if not config.api_key:
        raise Unavailable("OpenAI credentials are unavailable")
    if embedding:
        rate, output = config.embedding_usd_per_million, 0.0
    else:
        rate = config.input_usd_per_million
        output = (
            None
            if config.output_usd_per_million is None
            else config.output_usd_per_million * config.output_tokens
        )
    if rate is None or output is None:
        raise Unavailable("Explicit provider pricing is required")
    bound = (rate * input_tokens + output) * (config.retries + 1) / 1_000_000
    if bound * (3 if config.regenerate_once else 2) > config.max_request_usd:
        raise Unavailable("Request exceeds the external provider budget")
    from openai import OpenAI

    return OpenAI(
        api_key=config.api_key.get_secret_value(),
        base_url="https://api.openai.com/v1",
        timeout=config.timeout,
        max_retries=config.retries,
    )


def demo_allowed(config, source):
    if not config.demo_enabled or source != "SYNTHETIC":
        raise Unavailable("Demonstration providers require explicit synthetic mode")


def local_path(path):
    if path is None or not Path(path).is_dir():
        raise Unavailable("Approved local model weights are unavailable")
    return str(Path(path).resolve())


@lru_cache(maxsize=1)
def language_model(path, device, threads):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(threads)
    tokenizer = AutoTokenizer.from_pretrained(
        path, local_files_only=True, trust_remote_code=False
    )
    model = (
        AutoModelForCausalLM.from_pretrained(
            path,
            local_files_only=True,
            trust_remote_code=False,
            use_safetensors=True,
        )
        .to(device)
        .eval()
    )
    return tokenizer, model


def generate(config, source, messages, evidence, query, *, response_schema=Generated):
    try:
        if config.provider == "demo":
            if response_schema is not Generated:
                raise Unavailable("Demo provider cannot perform structured planning")
            demo_allowed(config, source)
            claims = []
            for entry in evidence[:3]:
                lines = re.split(r"(?<=[.!?])\s+|\n", entry.text)
                eligible = [line.strip() for line in lines if line.strip()]
                chosen = max(eligible, key=lambda line: len(terms(line) & terms(query)))
                claims.append(Claim(evidence_id=entry.id, quotation=chosen))
            return Generated(claims=claims), Usage(), "deterministic-extractive-v1"
        if config.provider == "openai":
            if not config.model:
                raise Unavailable("An OpenAI model must be configured")
            bound = sum(token_bound(m["content"]) + 16 for m in messages) + 512
            client = cloud_client(config, source, bound)
            result = client.chat.completions.parse(
                model=config.model,
                messages=messages,
                response_format=response_schema,
                temperature=config.temperature,
                max_completion_tokens=config.output_tokens,
            )
            parsed = result.choices[0].message.parsed
            if parsed is None:
                raise Unavailable("Provider declined the structured response")
            usage = Usage()
            if result.usage is not None:
                incoming, outgoing = (
                    result.usage.prompt_tokens,
                    result.usage.completion_tokens,
                )
                usage = Usage(
                    input_tokens=incoming,
                    output_tokens=outgoing,
                    estimated_usd=(
                        incoming * config.input_usd_per_million
                        + outgoing * config.output_usd_per_million
                    )
                    / 1_000_000,
                )
            return parsed, usage, result.model
        if config.provider == "local":
            import torch

            path = local_path(config.local_model)
            tokenizer, model = language_model(path, config.device, config.threads)
            inputs = tokenizer.apply_chat_template(
                messages,
                tokenize=True,
                add_generation_prompt=True,
                return_dict=True,
                return_tensors="pt",
            ).to(config.device)
            length = inputs["input_ids"].shape[-1]
            if length > config.context_tokens:
                raise Unavailable("Local prompt exceeds the context window")
            with torch.inference_mode():
                output = model.generate(
                    **inputs,
                    do_sample=False,
                    max_time=config.timeout,
                    max_new_tokens=config.output_tokens,
                )[0, length:]
            text = tokenizer.decode(output, skip_special_tokens=True)
            return (
                response_schema.model_validate_json(text),
                Usage(input_tokens=length, output_tokens=int(output.numel())),
                config.model or "approved-local-snapshot",
            )
        raise Unavailable("No generation provider is configured")
    except Unavailable:
        raise
    except Exception:
        raise Unavailable(
            "Generation provider is unavailable or returned invalid data"
        ) from None


def health(config):
    from inventra_ai.genai.embeddings.vectors import embedding_space

    return {
        "provider": config.provider,
        "model": config.model
        if config.provider != "demo"
        else "deterministic-extractive-v1",
        "embedding": embedding_space(config)[1],
        "external_enabled": config.allow_external,
        "demo_enabled": config.demo_enabled,
        "openai_configured": bool(
            config.api_key and config.allow_external and config.model
        ),
        "local_generation_weights_present": bool(
            config.local_model and config.local_model.is_dir()
        ),
        "local_embedding_weights_present": bool(
            config.local_embedding and config.local_embedding.is_dir()
        ),
        "local_dependencies_present": importlib.util.find_spec("transformers")
        is not None,
    }
