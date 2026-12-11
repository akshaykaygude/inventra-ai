# RAG evaluation

Use the labeled fictional corpus and held-out evaluation questions in `docs/knowledge-base`. The fixed evaluator compares semantic, keyword and hybrid retrieval at the same k. Recall measures relevant title coverage, precision credits distinct relevant titles per k, and reciprocal rank credits the first relevant title. Result records also report citation validation, expected verbatim numerical excerpts, abstention and latency. Ratings describe the deterministic local run. Optional RAGAS is available for separately designed and authorized evaluation.

```powershell
python -m inventra_ai.genai.cli providers
python -m inventra_ai.genai.cli parse docs/knowledge-base/fefo-policy.md
python -m inventra_ai.genai.cli create-kb --source SYNTHETIC --actor <admin-uuid> Demo
python -m inventra_ai.genai.cli ingest --source SYNTHETIC --actor <admin-uuid> --kb <kb-uuid> docs/knowledge-base/fefo-policy.md
python -m inventra_ai.genai.cli hybrid --source SYNTHETIC --actor <admin-uuid> --kb <kb-uuid> "FEFO-QA-17"
python -m inventra_ai.genai.cli evaluate --source SYNTHETIC --actor <admin-uuid> --kb <kb-uuid> docs/knowledge-base/heldout-evaluation.json
```

The CLI also supports index, reindex, semantic, keyword, ask and monitor. The ask command takes a JSON request file. Use separate fictional fixtures for tuning and holdout.
