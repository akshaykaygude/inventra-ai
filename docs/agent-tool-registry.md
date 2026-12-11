# Agent tool registry

`GET /api/v1/agents/tools` lists the registered tools for the selected source. The CLI `tools` command lists the full catalog. The catalog includes Pydantic schemas, permitted source types, authorization, response caps and time limits. The server binds validated filters and identity before calling LangChain StructuredTool.

Operational adapters use read-only transactions. Registered predictions reuse the ML inference path and can record prediction audit rows. Transient serialization failures and database deadlocks can be retried within the total attempt budget. Invalid, missing, unavailable, and inaccessible evidence returns sanitized errors. Tools carry source and provenance in their result envelope.
