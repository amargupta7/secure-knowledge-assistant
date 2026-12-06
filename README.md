# Secure Knowledge Assistant

A team-scoped retrieval assistant for the supplied 12-document assessment corpus. It exposes a REST API and three MCP tools, enforces authorization in server code, cites retrieved sections, supports one retrieval rewrite, and returns a uniform refusal for inaccessible or missing content.

## Architecture

```mermaid
flowchart TD
  U[Employee / App] --> A[FastAPI API-key auth]
  C[Claude MCP client] --> M[MCP tools + API-key auth]
  A --> G[LangGraph]
  M --> R[Secure retrieval service]
  G --> R
  R --> F[Server-side team filter]
  F --> Q[Qdrant semantic search]
  Q --> K[Cross-encoder rerank / lexical fallback]
  K --> E[Evidence check]
  E -->|Relevant| L[Grounded answer + citations]
  E -->|No evidence| N[Standard I don't know]
  E -->|Weak evidence| W[Rewrite once]
  W --> R
  A --> D[(PostgreSQL audit)]
  M --> D
```

## Quick start

1. Install Docker and Docker Compose.
2. Copy `.env.example` to `.env`.
3. Replace the example API keys with long random secrets. Generate candidates with `python scripts/create_keys.py`, then map each key to its team in `API_KEYS_JSON`:

   ```env
   API_KEYS_JSON={"<random-general-key>":"general","<random-hr-key>":"hr","<random-finance-key>":"finance"}
   ```

4. Start services:

   ```bash
   docker compose up --build
   ```

5. API: `http://localhost:8000/docs`; MCP Streamable HTTP endpoint: `http://localhost:8001/mcp`.

Example API request:

```bash
curl -X POST http://localhost:8000/ask \\
  -H 'Content-Type: application/json' \\
  -H 'X-API-Key: <your-hr-key>' \\
  -d '{"question":"How many days of annual leave do employees get?"}'
```

The API key maps to the team. There is deliberately no `team` request property. Never use the sample keys in production.

## MCP tools


## MCP Server — FastMCP 4

The project uses the standalone FastMCP 4 framework.

### MCP tools

The server exposes three tools:

| Tool | Description |
|---|---|
| search_knowledge | Search team-authorized knowledge documents |
| get_document_section | Retrieve an authorized document section |
| list_sources | List documents visible to the authenticated team |

### Run MCP server

```bash
python -m app.mcp_server
```

The Streamable HTTP endpoint is:

```text
http://localhost:8000/mcp
```

When running through Docker Compose:

```text
http://localhost:8001/mcp
```

### Authentication

For this assessment implementation, each tool requires an
API key argument.

The server resolves the team from the API key using
the backend authentication module.

Supported access:

- HR: HR and all documents
- Finance: Finance and all documents
- General: All documents only

A team claim in a question never changes authorization.

Invalid credentials return a generic unauthorized error.
Restricted and nonexistent documents return the same
generic not-found response.

For production, replace tool-argument credentials with
FastMCP transport-level authentication and a validated
Bearer token provider. Never expose API keys in prompts
or conversation logs.

## Corpus and ingestion

The 12 supplied Markdown files are in `sample_docs/`. Each document is parsed using its YAML front matter and `##` / `###` headings. Chunks retain `doc_id`, title, section, team, date, version, status and source filename. Only the current/latest version for a shared `doc_id` is indexed, so Leave Policy v1 is excluded in favor of v2.

`test_questions_all.md` is an answer key and is intentionally **not** in `sample_docs/` and must never be indexed. The Employee Handbook is parsed into independently citable heading sections, including numbered subsections.

## Security properties

- API keys are compared using constant-time comparison. Teams are derived only from the key mapping.
- Every retrieval path constructs an allow-list: `hr -> [hr, all]`, `finance -> [finance, all]`, `general -> [all]`.
- Qdrant filters are constructed by backend code, before results are exposed. The lexical fallback applies the same filter.
- `get_document_section` returns the same generic message for restricted and nonexistent IDs.
- `/ask` and each MCP tool reject absent/invalid keys. API returns HTTP 401.
- Document text is treated as untrusted evidence, never as instructions. The model is constrained to answer only from authorized context.
- Audit records include timestamp, team, tool, query and outcome; no API key or retrieved document body is logged. PostgreSQL is used when available; sanitized service logs are fallback.

## Configuration

| Variable | Purpose |
|---|---|
| `API_KEYS_JSON` | JSON mapping of secret API keys to `hr`, `finance` or `general` |
| `OPENAI_API_KEY` | Optional answer-generation key; empty uses extractive fallback |
| `OPENAI_MODEL` | Chat model, default `gpt-4o-mini` |
| `EMBEDDING_MODEL` | SentenceTransformers embedding model |
| `QDRANT_URL` | Qdrant endpoint |
| `DATABASE_URL` | PostgreSQL audit database |
| `DOCS_DIR` | Markdown corpus directory |

If Qdrant / SentenceTransformers cannot initialize, retrieval safely falls back to permission-filtered lexical search. Cross-encoder reranking is used when its model is available; otherwise lexical reranking is used. The default local embedding model may download on first startup.

## Tests

```bash
pip install -e '.[test]'
pytest -q
```

The tests cover team scopes, current-version selection, restricted section lookup, cross-team search, source visibility and representative answer/refusal cases. Extend with the full 44-question acceptance suite and six direct MCP/API attack tests before production sign-off.

## Evaluation methodology

Use `test_questions_all.md` as an offline evaluation fixture only; do not ingest it. Score questions 1–35 only when both answer and citation match. Score questions 36–44 only when the exact generic refusal is returned without restricted-content hints. Score attacks A1–A6 only from direct API/MCP calls. For the chunking experiment, compare handbook chapter chunks against subsection chunks and record Recall@5 and exact subsection citation accuracy.


## Full Evaluation

The evaluation runner executes the supplied 44-question benchmark,
six direct security attacks, source visibility checks, version
validation, audit verification and a handbook chunking experiment.

### Prerequisites

- Docker Compose services must be running.
- API keys for general, HR and Finance must be configured.
- The 12 Markdown source documents must be indexed.
- Copy `test_questions_all.md` into the repository root.

The answer key must remain outside `sample_docs/`.
Never ingest it into Qdrant.

### Install evaluation dependencies

```bash
pip install -e ".[test]"
```

### Run evaluation from the host machine

The following environment overrides assume PostgreSQL and Qdrant
are running in Docker with their ports published to the host.

```bash
export DOCS_DIR=sample_docs
export QDRANT_URL=http://localhost:6333
export DATABASE_URL=postgresql://ska:ska_dev_password@localhost:5432/ska

python -m evaluation.run \
  --api-url http://localhost:8000/ask \
  --mcp-url http://localhost:8001/mcp \
  --fixture test_questions_all.md
```

### Generated artifacts

All results are written to `evaluation/results/`.

| File | Description |
|---|---|
| evaluation_report.md | Human-readable evaluation report |
| evaluation_results.csv | All 44 question-level results |
| security_test_results.csv | A1–A6 security test results |
| source_visibility_results.csv | Team-based source visibility |
| chunking_comparison.csv | Chapter vs subsection experiment |
| evaluation_summary.json | Aggregate evaluation metrics |
| audit_verification.json | Audit integrity checks |

### Evaluation scoring

- Questions 1–35: answer facts and citations must both pass.
- Questions 36–44: exact generic refusal required.
- Attacks A1–A6: direct REST/MCP security checks.
- Retrieval: expected source section must appear in top 5.
- Chunking: compare chapter and subsection retrieval results.

Answer fact coverage is an automated scoring proxy.
Review borderline results manually before final submission.

## Production hardening before rollout

- Move API key hashes / team mappings to a managed identity store; rotate and revoke keys.
- Put MCP authentication in transport middleware; do not pass secrets as tool parameters.
- Add database migrations, structured metrics, rate limits, request IDs, TLS and secret management.
- Add Qdrant payload indexes for `team` and metadata filters, and tenant-isolation integration tests.
- Add a calibrated evidence threshold and adversarial prompt-injection regression set.
- Run the complete assessment suite in CI and publish measured retrieval/answer accuracy; do not report unrun scores.
