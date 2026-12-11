# Agent evaluation

Run `python -m inventra_ai.agentic_ai.cli evaluate` for the independently labeled deterministic routing, arithmetic, source guard, budget, and checkpoint fixtures. The output includes scenario-level expectations, actual routing and aggregate latency. To retain the fictional result, run `persist-evaluation --admin UUID --source SYNTHETIC` from the CLI.

The integration suite adds authenticated API, source and owner isolation, checkpoint persistence, approval resume, rejection, revision, and operational business evidence checks. The operational fixture uses fictional data in the dedicated PostgreSQL test database. Forecast and anomaly tests abstain when no eligible model exists.

Report provider-assisted reasoning as a distinct result. The deterministic fixtures require zero model credentials and provide no measure of actual LLM reasoning quality.
