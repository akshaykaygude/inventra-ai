# Retrieval augmented generation

A request declares its source. The application validates ownership and classifies the question with bounded rules. It retrieves document and applicable business evidence, builds a versioned LangChain chat prompt, and invokes the configured provider. Approved excerpts carry server-issued evidence IDs. The returned structured claims must match entire included excerpts and existing IDs. An empty answer, missing scope, stale source or invalid citation produces an explicit unavailable or abstention state.
