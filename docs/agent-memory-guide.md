# Agent memory

Conversation ownership and source are checked through the DEV-022 conversation service. Runs retain bounded references to prior runs and recommendations in the same conversation. The graph records the number of authorized prior questions available. Current recommendations rely on freshly retrieved evidence.

Terminal checkpoints become eligible for cleanup after the configured retention window. The local `prune-checkpoints --admin UUID --source SOURCE` command removes eligible threads in batches of up to 200 and records an audit event. It preserves application records and live threads. Audit and recommendation records follow deployment data-retention policy.
