# Generative AI architecture

```mermaid
flowchart LR
  Admin --> API[Active Admin API]
  API --> KB[Private knowledge base]
  KB --> Search[Keyword and vector retrieval]
  API --> Existing[Inventory, analytics and prediction services]
  Search --> Prompt[Bounded evidence]
  Existing --> Prompt
  Prompt --> Provider[Configured provider]
  Provider --> Validate[Exact excerpt and citation validation]
  Validate --> History[Scoped conversation and telemetry]
```

A language model proposes structured excerpt selections. Auth, ownership, retrieval, evidence construction and approval happen in application code. Assistant requests can read inventory and write assistant metadata or existing prediction history. Inventory controls remain authoritative.
