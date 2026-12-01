# System architecture

[Back to README](../README.md)

## Design principles

- Structured XBRL facts are the authority for supported reported metrics.
- Python and SQL perform deterministic calculations; the LLM interprets results.
- Corporate disclosures provide qualitative context, not a replacement for validated numbers.
- Provenance travels with every fact, passage and derived calculation.
- Use one bounded orchestrator with specialized tools before introducing autonomous agents.

## Confirmed tech stack

| Layer | Choice |
|---|---|
| Language | Python |
| Structured store | PostgreSQL |
| Document vectors | FAISS |
| Orchestration | LangGraph |
| API | FastAPI |
| UI | Streamlit |

Weeks 1–4 run locally without paid APIs. FAISS-style retrieval and a LangGraph-style state graph are pure-Python stand-ins that keep the planned node layout without Mac package installs. FastAPI and Streamlit arrive in Week 5.

## Data and request flows

```mermaid
flowchart TD
    SEC[SEC EDGAR] --> RAW[Raw JSON and HTML cache]
    RAW --> X[Canonical XBRL extraction]
    RAW --> P[Section-aware filing parser]
    X --> Q[Data quality checks]
    P --> CH[Chunking and embedding]
    Q --> DB[(PostgreSQL facts)]
    CH --> IX[(FAISS and keyword index)]
    USER[User] --> UI[Streamlit]
    UI --> API[FastAPI]
    API --> PLAN[Typed query planner]
    PLAN --> SQL[Read-only financial tool]
    PLAN --> RAG[Hybrid document retriever]
    SQL --> DB
    RAG --> IX
    SQL --> CALC[Python financial calculator]
    SQL --> VERIFY[Evidence verifier]
    CALC --> VERIFY
    RAG --> VERIFY
    VERIFY --> RESP[Grounded response]
    RESP --> API
```

## Structured analytics tool

Expose typed, allowlisted functions rather than unconstrained SQL generation for the MVP:

```python
get_financial_metric(company, metric, period, as_of=None)
get_income_statement(company, period)
get_balance_sheet(company, period)
get_cash_flow(company, period)
compare_companies(companies, metrics, periods)
calculate_financial_ratio(metric, facts)
calculate_growth_rate(current, previous)
calculate_cagr(start, end, periods)
analyze_financial_trend(company, metric, periods)
```

All returned data carries currency or unit, period start/end, fiscal labels, fact IDs, source URL and selection policy. Calculations store operands, formula and rounding convention. An optional advanced text-to-SQL module must be constrained to approved views, validated read-only statements, row limits and timeouts.

## Document retrieval

Index section-aware passages from business descriptions, risk factors, management's discussion and analysis (MD&A), financial statements, notes, and legal proceedings. Preserve headings, filing accession, section path, text offsets and source anchors. Handle tables separately when flattening would lose row or column meaning. Store vectors in a local FAISS-style `IndexFlatIP` file under `data/processed/faiss`; keep chunk text and provenance in PostgreSQL. Embeddings are a free hashed bag-of-words model in pure Python so Week 3 needs no Mac package installs and no paid API.

| Parameter | Proposed starting value |
|---|---|
| Chunk size | 500–800 tokens |
| Overlap | 100 tokens |
| Semantic candidates | 20 |
| Keyword candidates | 20 |
| Final reranked passages | 5 |
| Filters | Company, fiscal period, filing form, section, filed-at cutoff |

```mermaid
flowchart TD
    Q[Question and metadata filters] --> V[Vector similarity search]
    Q --> K[Full-text keyword search]
    V --> F[Reciprocal rank fusion]
    K --> F
    F --> R[Cross-encoder reranking]
    R --> E[Evidence passages with source IDs]
```

Reciprocal rank fusion combines rankings using `score(d) = sum(1 / (k + rank_i(d)))`. Start with a configurable `k = 60`; tune against a development retrieval set. Record embedding model version, chunker version and index parameters. Apply access/metadata filters before or during retrieval and verify candidate eligibility afterwards.

## LangGraph orchestration

Suggested state fields: `question`, `intent`, `companies`, `metrics`, `periods`, `as_of`, `tool_results`, `evidence`, `calculations`, `warnings`, `retry_count`, `verification_status`, `answer`.

| Intent | Example | Route |
|---|---|---|
| Numerical | Apple's FY2025 revenue | SQL |
| Qualitative | Apple's disclosed risks | RAG |
| Comparison | Compare Apple and Microsoft | SQL + Python |
| Financial reasoning | Calculate revenue CAGR | SQL + Python |
| Hybrid | Why did revenue increase? | SQL + Python as needed + RAG |
| Comprehensive | Analyze financial performance | All applicable tools |

```mermaid
flowchart TD
    Q[User question] --> P[Query planner]
    P --> I{Intent and data needs}
    I --> S[Financial data tool]
    I --> R[Document retrieval tool]
    S --> C[Calculator when needed]
    S --> V[Evidence verification]
    C --> V
    R --> V
    V --> OK{Sufficient evidence?}
    OK -->|Yes| A[Generate cited answer]
    OK -->|No, retry available| P
    OK -->|No, limit reached| N[Partial answer or abstention]
```

Suggested nodes: `query_planner`, `financial_data_agent`, `document_retrieval_agent`, `calculation_agent`, `evidence_verifier`, `response_generator`. The planner should output a validated Pydantic schema. Parallelize independent operations with bounded concurrency. Use a configurable retry budget (initially one evidence retry) and a maximum request duration.

## Evidence synthesis and citations

The generator receives only validated results and selected disclosures. Numerical claims reference fact or calculation IDs. Qualitative claims reference indexed passage IDs. A response validator checks all cited IDs against the retrieved evidence, checks numerical values and units against tool results, and flags claims that lack support. Citation existence does not itself establish entailment; evaluate whether evidence actually supports each material claim.

Each citation should expose company, form, accession number, fiscal period, filed date, section or XBRL tag, source URL and passage excerpt where applicable. For derived values, link to the source of each input and show the calculation. Separate management's explanations from analytical interpretations; avoid presenting correlation or management attribution as proven causation.

## Reliability and security

- Read-only DB role for the API; separate ingestion writer role.
- Parameterized queries, allowlisted metrics, validated arguments and response size limits.
- Preserve raw data and version transformation logic.
- Treat retrieved documents as untrusted text, never instructions. Do not execute code found in filings.
- Reject unsupported tool requests and prevent arbitrary SQL or network access by the LLM.
- Apply timeouts, bounded retries, caching, structured error handling and request rate limits.
- Store secrets outside Git and redact credentials and sensitive headers from traces.
- Log tool routing, retrieval results, calculation inputs, latency and verification outcomes.
- Explicitly state missing data, ambiguity, stale coverage and incomparable periods.
