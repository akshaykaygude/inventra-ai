# GenAI security and privacy

External transmission and credentials are disabled by default. Use `INVENTRA_GENAI_CONFIG` for the server’s settings and `INVENTRA_GENAI_OPENAI_API_KEY` for the secret. The OpenAI adapter requires explicit global permission, separate operational permission for that source, model identity, input and output pricing and a positive monetary limit. Bounded retries and conservative token bounds are included in the budget. Provider selection is explicit. Model APIs are accessed only by server adapters.

Local provider paths are approved server-side snapshots. Transformers and Sentence Transformers use local files, trusted tensor serialization formats and disabled remote code. Download decisions depend on model cards, license terms, memory and disk size. Demonstration models are confined to explicitly enabled synthetic mode.

Controls include active Admin ownership, typed source selection, read-only operational queries, allowlisted query composition, bounded ingestion, exact excerpts and server-validated citations. Retrieved content may still contain subtle adversarial or misleading prose. Review recommendations and deterministic expiry restrictions before acting.
