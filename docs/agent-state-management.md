# Agent state and persistence

Application migration `20261211_0012` creates the `agentic` schema. It contains runs, tasks, execution events, tool calls, recommendations, approval requests, approval events and evaluation runs. Audit tables reject updates, deletes and truncation via database triggers.

LangGraph independently manages `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs` and `checkpoint_writes` in `agentic_checkpoint`. Setup serializes its migrations. Alembic tracks application metadata and excludes the checkpoint-managed schema from comparison. Downgrade removes both DEV-023 schemas.

The server uses a run UUID as the checkpoint thread after an owner and source lookup. A row lock serializes execution, approval decisions, cancellation and resume for that run. The serializer disables pickle fallback. Checkpoints contain bounded evidence and results, including compact citation excerpts. The request payload lives in the run record while active and is cleared on finalization or cancellation.
