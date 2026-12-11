"""Model-scoped embedding providers and dimensionality validation."""

import hashlib
import json
from functools import lru_cache

import numpy as np

from inventra_ai.genai.contracts.types import Unavailable
from inventra_ai.genai.providers.adapters import (
    WORDS,
    cloud_client,
    demo_allowed,
    local_path,
    token_bound,
)


def hash_embedding(text, dimension):
    vector = np.zeros(dimension)
    counts = {}
    for token in WORDS.findall(text.casefold()):
        if len(token) > 1:
            counts[token] = counts.get(token, 0) + 1
    for token, count in counts.items():
        value = hashlib.blake2b(token.encode(), digest_size=8).digest()
        index = int.from_bytes(value, "little") % dimension
        vector[index] += (1 if value[0] & 1 else -1) * np.sqrt(count)
    return vector


@lru_cache(maxsize=1)
def sentence_model(path, device, threads):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(threads)
    return SentenceTransformer(
        path,
        device=device,
        trust_remote_code=False,
        local_files_only=True,
        model_kwargs={"use_safetensors": True},
    )


def embedding_space(config):
    data = {
        "provider": config.embedding_provider,
        "model": config.embedding_model,
        "revision": config.embedding_revision,
        "dimension": config.dimension,
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(), data


def validate_vectors(raw, count, dimension):
    vectors = np.asarray(raw, dtype=np.float32)
    if vectors.shape != (count, dimension) or not np.isfinite(vectors).all():
        raise Unavailable("Embedding provider returned incompatible vectors")
    norms = np.linalg.norm(vectors.astype(float), axis=1)
    if (norms <= 0).any():
        raise Unavailable("Embedding provider returned an empty vector")
    return (vectors / norms[:, None]).tolist()


def embed(config, source, texts):
    try:
        if config.embedding_provider == "demo":
            demo_allowed(config, source)
            raw = [hash_embedding(text, config.dimension) for text in texts]
        elif config.embedding_provider == "local":
            model = sentence_model(
                local_path(config.local_embedding), config.device, config.threads
            )
            raw = model.encode(texts, batch_size=16, show_progress_bar=False)
        else:
            client = cloud_client(
                config,
                source,
                sum(map(token_bound, texts)) + len(texts) * 8,
                embedding=True,
            )
            result = client.embeddings.create(
                model=config.embedding_model, input=texts, dimensions=config.dimension
            )
            if sorted(item.index for item in result.data) != list(range(len(texts))):
                raise Unavailable("Embedding response indexes are invalid")
            raw = [
                item.embedding
                for item in sorted(result.data, key=lambda item: item.index)
            ]
        return validate_vectors(raw, len(texts), config.dimension)
    except Unavailable:
        raise
    except Exception:
        raise Unavailable("Embedding provider is unavailable") from None
