# Project plan and development roadmap

[Back to README](../README.md)

## Objective

Build an end-to-end financial research assistant capable of combining reliable numerical analysis with retrieval over corporate disclosures. Deliver a working MVP before adding advanced models and multi-agent complexity.

**Proposed duration:** 35 development days (approximately five weeks at seven development days per week; longer if working part-time). This is an estimate, not a commitment.

## Milestones

| Phase | Days | Deliverable |
|---|---:|---|
| 1. Data ingestion | 1–5 | Validated SEC ingestion and database |
| 2. Analytics engine | 6–9 | Deterministic SQL/Python metrics |
| 3. Document RAG | 10–14 | Indexed filings and hybrid retrieval |
| 4. AI orchestration | 15–20 | Tool routing and evidence-backed answers |
| 5. Dashboard | 21–24 | Interactive financial research interface |
| 6. Evaluation | 25–29 | Benchmark results and error analysis |
| 7. Deployment | 30–35 | Reproducible application and documentation |

```mermaid
gantt
    title Relative development schedule (illustrative)
    dateFormat YYYY-MM-DD
    axisFormat %b %d
    section Core pipeline
    Data ingestion       :a1, 2027-01-01, 5d
    SQL and analytics    :a2, after a1, 4d
    Hybrid RAG           :a3, after a2, 5d
    Agent orchestration  :a4, after a3, 6d
    section Productization
    Dashboard            :a5, after a4, 4d
    Evaluation           :a6, after a5, 5d
    Deployment           :a7, after a6, 6d
```

The diagram uses placeholder calendar dates solely to display relative durations; no actual start date has been selected.

## Phase 1 — Data ingestion and ETL (days 1–5)

Week 1 is loaded for the Apple and Microsoft pilot. The other three companies stay out of the database until this pilot is accepted. Week 2 has not started.

- [x] Initialize repository, Python environment, configuration and local PostgreSQL.
- [x] Implement SEC API client with identifying User-Agent, caching, rate limiting and retries.
- [x] Retrieve company metadata, filing histories, 10-K/10-Q documents and Company Facts JSON.
- [x] Store raw inputs and ingestion metadata for reproducibility.
- [x] Extract structured financial facts and parse HTML filing sections.
- [x] Build canonical XBRL tag mappings and unit normalization.
- [x] Resolve duplicates, amendments, restatements, reporting periods and quarterly versus year-to-date values.
- [x] Write normalized facts and filing metadata into PostgreSQL.
- [x] Implement incremental, idempotent ingestion and data quality tests.

**Deliverables:** ETL pipeline, PostgreSQL schema, data dictionary, ingestion logs, data quality report.

**Acceptance criteria:** Two pilot companies can be ingested repeatedly without duplicate logical records; selected annual facts reconcile with original statements; unsupported facts are flagged rather than silently imputed. Expand scope once the pilot passes.

## Phase 2 — Financial analytics (days 6–9)

Stack for later weeks: Python, LangGraph, FAISS, PostgreSQL, FastAPI, Streamlit. Week 2 stays on Python + PostgreSQL calculations.

- [x] Implement financial metric queries and statement retrieval.
- [x] Implement growth rates, profitability, liquidity, leverage, CAGR and free cash flow calculations.
- [x] Add cross-company comparison and time-series analysis.
- [x] Add fiscal-period compatibility checks and missing-data handling.
- [x] Write unit tests for formula correctness, zero denominators, negative bases and missing periods.

**Deliverables:** SQL query layer, Python calculation library, comparison tables, tests.

**Acceptance criteria:** Numerical outputs are deterministic, traceable to their input fact IDs, and consistent with independently calculated reference examples.

## Phase 3 — Financial document RAG (days 10–14)

Vectors use a local FAISS-style flat index. Chunk text and FTS stay in PostgreSQL. Embeddings are pure Python so Week 3 needs no Mac package installs and no paid API.

- [x] Extract business overview, risk factors, MD&A, statements, notes and legal proceedings from filings.
- [x] Implement section-aware chunking and stable citation anchors.
- [x] Generate embeddings and index passages using FAISS and PostgreSQL full-text search.
- [x] Implement company, filing, period and section filters.
- [x] Combine keyword and semantic rankings using reciprocal rank fusion.
- [x] Rerank candidates with a cross-encoder.
- [x] Evaluate retrieval against labeled evidence passages.

**Deliverables:** Document index, retrieval API, provenance metadata, retrieval experiment report.

**Acceptance criteria:** Returned evidence has a valid filing identifier and source link; retrieval can be compared to keyword-only and vector-only baselines.

## Phase 4 — Agentic AI orchestration (days 15–20)

Local LangGraph-style graph in pure Python so Week 4 needs no Mac package installs and no paid LLM. Answers are assembled only from tool results.

- [x] Implement a typed query planner extracting intent, companies, metrics and fiscal periods.
- [x] Define structured financial, calculation and retrieval tools.
- [x] Build LangGraph workflow and explicit routing rules.
- [x] Execute independent calls concurrently where appropriate.
- [x] Validate numerical claims against tool results.
- [x] Validate citation IDs and evidence coverage.
- [x] Implement bounded retries, ambiguity handling and abstention.
- [x] Add structured logs and regression tests for every query category.

**Deliverables:** Query planner, orchestration graph, evidence verifier, answer generator.

**Acceptance criteria:** Numerical, qualitative, comparative and hybrid questions route correctly in integration tests; unsupported questions receive honest limitations rather than fabricated numbers or sources.

## Phase 5 — Dashboard and API (days 21–24)

Local stdlib API + HTML dashboard run without Mac package installs. FastAPI and Streamlit adapters are included for later.

- [x] Build FastAPI routes with validated request and response schemas.
- [x] Build Streamlit company overview and company comparison pages.
- [x] Add Plotly trends, financial statement tables and ratio charts.
- [x] Build assistant chat with evidence links, calculation details and warnings.
- [x] Add searchable filing explorer, fiscal-period filters and CSV export.

**Deliverables:** API, four-page Streamlit interface and end-to-end demonstration.

**Acceptance criteria:** A user can select two companies, compare a financial metric, ask why it changed, and open the supporting filing from the response.

## Phase 6 — Evaluation (days 25–29)

- [x] Create a manually verified 200-question benchmark covering six task types.
- [x] Add compatible public benchmark examples separately; preserve original task context.
- [x] Run LLM-only, vector RAG, SQL-only and hybrid baselines.
- [x] Measure accuracy, retrieval, citation validity, abstention, latency and cost.
- [x] Analyze error categories and rerun after documented improvements.
- [x] Publish reproducible results, figures and limitations.

**Deliverables:** Benchmark, evaluation scripts, comparative report and failure analysis.

**Acceptance criteria:** All baselines use documented comparable settings; actual measured results and denominators are reported, whether or not targets are met.

**Week-6 notes:** Pilot scored set is AAPL/MSFT only (`data/evaluation/benchmark_200.jsonl`). Public-style prompts live separately in `data/evaluation/public_benchmark_examples.jsonl`. LLM-only is an abstention stub (no paid model API). Figures: `reports/figures/` (dashboard PNGs + metric/baseline SVGs). Re-run: `PYTHONPATH=src python -m evaluation.run_evaluation`.

## Phase 7 — Deployment and MLOps (days 30–35)

- [x] Containerize API, UI and database with Docker Compose.
- [x] Add Alembic database migrations and setup commands.
- [x] Add GitHub Actions tests and linting.
- [x] Configure secrets, structured logging, tracing and monitoring.
- [x] Document ingestion, startup, evaluation and troubleshooting.
- [x] Record a demo and finalize GitHub README.

**Deliverables:** Reproducible deployment, CI, operational documentation and portfolio demonstration.

**Acceptance criteria:** A clean environment can start the documented services and run a smoke test without exposing credentials.

**Week-7 notes:** `Dockerfile` + `docker-compose.yml` (`db`/`migrate`/`api` + optional `ingest`). Alembic revision `0001_initial`. CLI: `finsight-db`. Observability: JSON logs, `X-Request-Id`, `/api/v1/ready`, `/api/v1/metrics`. CI: `.github/workflows/ci.yml`. Ops: `docs/OPERATIONS.md`. Demo: `scripts/demo_walkthrough.sh` → `reports/demo_walkthrough.md`. No GitHub push performed.

## MVP versus advanced scope

The minimum valuable system has two companies, annual filings, about ten canonical metrics, a deterministic calculation layer, one hybrid retrieval index, a typed router and clickable citations. Expand to five companies, 20+ metrics, quarterly periods and full evaluation only after the MVP passes.

## Key risks

| Risk | Mitigation |
|---|---|
| Inconsistent XBRL tags | Versioned mapping registry, reconciliation against statements |
| Fiscal-year differences | Preserve actual dates and label company-specific fiscal periods |
| Restatements and amendments | Retain vintages and explicit as-of selection policy |
| Quarterly/YTD confusion | Derive quarters only from compatible cumulative facts |
| Citation hallucinations | Allow only validated source identifiers in generated answers |
| Retrieval misses | Metadata filtering, hybrid search, reranking and abstention |
| LLM cost and latency | Cache, bounded retries, parallel independent calls, tracing |
| Scope creep | Single orchestrator first; advanced agents and anomaly detection later |
