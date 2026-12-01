# Repository structure, deployment and MLOps

[Back to README](../README.md)

## Proposed repository layout

The following is the intended implementation structure; only Markdown documentation is delivered at the planning stage.

```text
FinSight-AI/
├── README.md
├── LICENSE
├── pyproject.toml
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── alembic/
├── configs/
│   ├── companies.yaml
│   ├── metrics.yaml
│   └── retrieval.yaml
├── data/
│   ├── raw/
│   ├── processed/
│   └── evaluation/
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_financial_analysis.ipynb
│   ├── 03_retrieval_experiments.ipynb
│   └── 04_model_evaluation.ipynb
├── src/
│   ├── ingestion/
│   │   ├── sec_client.py
│   │   ├── filing_parser.py
│   │   ├── xbrl_extractor.py
│   │   └── pipeline.py
│   ├── database/
│   │   ├── models.py
│   │   ├── connection.py
│   │   └── queries.py
│   ├── analytics/
│   │   ├── financial_metrics.py
│   │   ├── ratios.py
│   │   ├── growth.py
│   │   └── comparison.py
│   ├── retrieval/
│   │   ├── chunking.py
│   │   ├── embeddings.py
│   │   ├── vector_search.py
│   │   ├── keyword_search.py
│   │   ├── hybrid_search.py
│   │   └── reranker.py
│   ├── agents/
│   │   ├── planner.py
│   │   ├── financial_agent.py
│   │   ├── retrieval_agent.py
│   │   ├── verifier.py
│   │   ├── state.py
│   │   └── workflow.py
│   ├── evaluation/
│   │   ├── benchmark.py
│   │   ├── baselines.py
│   │   ├── metrics.py
│   │   └── run_evaluation.py
│   └── api/
│       ├── main.py
│       ├── routes.py
│       └── schemas.py
├── app/
│   ├── Home.py
│   └── pages/
│       ├── financial_dashboard.py
│       ├── company_comparison.py
│       ├── ai_assistant.py
│       └── filing_explorer.py
├── tests/
│   ├── test_ingestion.py
│   ├── test_financial_metrics.py
│   ├── test_sql.py
│   ├── test_retrieval.py
│   ├── test_agents.py
│   └── test_api.py
├── reports/
│   ├── figures/
│   ├── evaluation_report.md
│   └── findings.md
├── docs/
│   ├── PROJECT_PLAN.md
│   ├── ARCHITECTURE.md
│   ├── DATA_MODEL.md
│   ├── API_AND_UI.md
│   ├── EVALUATION.md
│   ├── DEPLOYMENT.md
│   └── PORTFOLIO.md
└── .github/
    └── workflows/
        └── ci.yml
```

## Deployment topology

Docker Compose services: `db` (PostgreSQL with persistent storage), `api` (FastAPI), `ui` (Streamlit), and an optional one-off `ingestion` service for data synchronization. Document vectors stay in a FAISS-style file index. Use health checks and explicit migrations. Keep the database on a private network; expose only the necessary UI/API endpoints. For a public demo, use authentication or rate limits and a separate restricted demo database.

## Planned configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | API read-only DB connection |
| `INGEST_DATABASE_URL` | Ingestion writer connection |
| `SEC_USER_AGENT` | Identifying SEC access header |
| `LLM_PROVIDER` | Selected model provider |
| `LLM_MODEL` | Pinned model identifier |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | Provider credential, only if applicable |
| `EMBEDDING_MODEL` | Versioned embedding model |
| `MAX_TOOL_RETRIES` | Bounded orchestration retries |
| `REQUEST_TIMEOUT_SECONDS` | Overall request budget |
| `LOG_LEVEL` | Structured logging verbosity |

Include placeholders in `.env.example`; never commit `.env`, API keys, DB passwords, or raw traces containing credentials. Use a dependency lockfile and versioned configuration.

## CI/CD and tests

- Lint and format with a consistent Python toolchain; optionally run static type checking.
- Unit tests: XBRL normalization, fiscal dates, restatements, formulas, routing and citation validation.
- Integration tests: PostgreSQL, FAISS-style retrieval, migrations, ingestion idempotency, API contracts and retrieval.
- Security tests: invalid SQL/tool inputs, prompt injection in documents, secret redaction and request limits.
- Use checked-in small fixtures or mocked network/model responses for deterministic CI. Do not depend on live SEC or paid model APIs in normal unit tests.
- Run a container build and smoke test in CI; keep expensive live benchmarks opt-in.

## Startup workflow (implemented)

See [`docs/OPERATIONS.md`](../docs/OPERATIONS.md).

```bash
./scripts/setup.sh
finsight-db upgrade
finsight-ingest && finsight-index
finsight-serve
./scripts/smoke_test.sh
# or
docker compose up -d --build
```


## Observability

Log request ID, model/version, data snapshot, intent, tool names, durations, record counts, retrieved source IDs, verification status, error category and token/cost estimates. Langfuse can trace LLM/tool interactions; MLflow can track benchmark configurations and comparative results. Keep instrumentation optional for local use and redact sensitive fields.

## Maintenance

Run incremental ingestion on a configured schedule, respecting SEC access policies. Monitor last successful ingest, expected filing coverage, stale facts, mapping failures, retrieval quality and database health. Preserve older data vintages and index versions for reproducibility. Re-run evaluation after changing models, prompts, embeddings, mappings or verification logic.

## Git hygiene

Ignore environment files, virtual environments, caches, large raw filings and generated database contents. Keep small reproducible fixtures and curated evaluation datasets where licensing permits. Track important report figures and demo assets; avoid blanket ignore rules that exclude published charts. Select a code license deliberately and document separate terms for SEC content and benchmark datasets.
