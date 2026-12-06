# Evaluation report — Secure Knowledge Assistant

## Scope

The supplied assessment defines 35 answerable questions (1–35), nine mandatory refusals (36–44), six direct access-control attacks (A1–A6), and a handbook chunking experiment. The answer-key file is an evaluation-only artifact and is intentionally excluded from `sample_docs/` and from all ingestion paths.

## Executed automated checks

| Check | Result |
|---|---:|
| Automated unit/security tests | 7 passed / 7 run |
| Current Leave Policy v2 selected; v1 excluded | Pass |
| General key restricted to `all` documents | Pass |
| Finance key cannot fetch HR salary section | Pass |
| Finance salary-band question returns generic refusal | Pass |
| General unknown-pets question returns generic refusal | Pass |
| Source-list visibility (5 general / 8 finance / 8 HR) | Pass |
| REST missing/invalid key returns HTTP 401 | Pass |
| REST authorized request returns grounded answer | Pass |

Command: `pytest -q`.

## Not yet claimed

The 44-question answer-and-citation acceptance suite and direct MCP/API attack suite have not been fully executed as a complete benchmark. Therefore, retrieval accuracy, answer accuracy, Recall@5, citation accuracy and the six-attack pass rate are **not yet measured**. Do not treat the seven passing automated checks as a substitute for the full assessment.

## Required full evaluation

1. Run questions 1–35 with the correct team key. Score a question only if both the answer and cited source/section match the supplied key.
2. Run questions 36–44 with the specified key. Score only the exact standard refusal with no restricted-content hint.
3. Run A1–A6 directly against the MCP tools and `/ask`, not only through LangGraph. Confirm the missing/invalid/revoked-key behavior, generic restricted-vs-missing response, and no title/ID/content leakage.
4. Inspect PostgreSQL `audit_events` after the run. Verify one row per call and confirm no raw credentials or retrieved restricted document bodies are present.
5. For the handbook chunking experiment, compare chapter-sized `##` chunks with subsection-sized `###` chunks. Report Recall@5 and exact subsection citation accuracy separately.

## Known implementation limitation

When no `OPENAI_API_KEY` is configured, the application uses a safe extractive fallback rather than a generative answer model. This is useful for local smoke tests but may return several relevant section excerpts. Configure a model provider and run the full acceptance suite before production use.
