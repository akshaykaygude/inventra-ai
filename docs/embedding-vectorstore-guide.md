# Embeddings and vector retrieval

Prepare PostgreSQL 16 with pgvector available to the database. Apply Alembic as a role authorized to enable the extension or have the database administrator enable it before migration. A version rollback preserves the shared vector extension.

Embedding spaces bind provider, model ID, revision and dimension. Local Sentence Transformers weights must already be available as an approved local snapshot. Set the dimension to match the model. The deterministic synthetic provider uses 384-dimensional normalized term hashes by default.

Exact cosine ranking is bounded by the knowledge base size and result limits. PostgreSQL GIN text search supports token matching and a separate exact identifier signal. Hybrid search uses reciprocal rank fusion with constant 60. Reranking supports lexical overlap and optional approved local cross-encoder weights. Scores describe similarity or ranking. Recursive splitting estimates tokens at four characters each. Context admission uses a more conservative UTF-8 byte bound.
