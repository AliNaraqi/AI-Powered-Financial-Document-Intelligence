# Data sources, ingestion and financial schema

[Back to README](../README.md)

## Data sources

| Source | Purpose | Link |
|---|---|---|
| SEC EDGAR | Official 10-K and 10-Q filings | [Search filings](https://www.sec.gov/edgar/search/) |
| Company Facts API | Structured standardized XBRL facts | [SEC API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) |
| SEC financial statement datasets | Optional bulk statement extraction | [Data sets](https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets) |
| FinQA | Numerical reasoning benchmark | [Repository](https://github.com/czyssrs/FinQA) |
| FinanceBench | Evidence-grounded financial QA | [Repository](https://github.com/patronus-ai/financebench) |
| TAT-QA | Tabular and textual reasoning benchmark | [Repository](https://github.com/NExTplusplus/TAT-QA) |

Check source terms and benchmark licenses before redistributing raw content. Public benchmark examples are evaluation inputs, not training data for this initial project.

## Company universe

| Company | Ticker | CIK (zero-padded) |
|---|---|---|
| Apple | AAPL | 0000320193 |
| Microsoft | MSFT | 0000789019 |
| NVIDIA | NVDA | 0001045810 |
| Amazon | AMZN | 0001018724 |
| Alphabet | GOOGL | 0001652044 |

Target FY2021–FY2025, approximately 100 annual and quarterly filings, and 20+ standardized metrics. Fiscal-year dates differ by company; year labels alone do not establish comparability.

Example endpoints:

- Apple facts: https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json
- Apple submissions: https://data.sec.gov/submissions/CIK0000320193.json

## Ingestion workflow

1. Fetch company submissions and Company Facts JSON; cache responses and metadata.
2. Select filings by form, fiscal coverage and accession. Include amendments according to a documented policy.
3. Download original primary filing HTML from SEC Archives; store raw snapshots and hashes.
4. Extract normalized facts from XBRL and parse filing sections.
5. Map company-specific standard tags to canonical metrics; record unsupported/custom tags for manual review or later inline-XBRL extraction.
6. Validate units, dates, contexts, duplicates, signs and reconciliation checks.
7. Upsert company, filing, fact and chunk records idempotently.
8. Generate and index embeddings; record index version.
9. Publish counts, quality checks, failures and data coverage.

Use a descriptive User-Agent with contact details, bounded concurrency, local caching, exponential backoff and respect SEC access policy (published maximum 10 requests/second; configure a lower application limit). Recheck policies before running ingestion.

## Relational schema

```mermaid
erDiagram
    COMPANIES ||--o{ FILINGS : publishes
    FILINGS ||--o{ FINANCIAL_FACTS : reports
    FILINGS ||--o{ DOCUMENT_CHUNKS : contains
    METRIC_DEFINITIONS ||--o{ FINANCIAL_FACTS : standardizes
    METRIC_DEFINITIONS ||--o{ XBRL_MAPPINGS : maps
    COMPANIES {
        bigint company_id PK
        string cik UK
        string ticker
        string company_name
        string sector
        string industry
    }
    FILINGS {
        bigint filing_id PK
        bigint company_id FK
        string accession UK
        string form
        date period_end
        date filed_at
        string source_url
    }
    FINANCIAL_FACTS {
        bigint fact_id PK
        bigint filing_id FK
        bigint metric_id FK
        decimal value
        string unit
        date period_start
        date period_end
        string xbrl_tag
        string context_key
    }
    DOCUMENT_CHUNKS {
        bigint chunk_id PK
        bigint filing_id FK
        string section
        string chunk_text
        string source_anchor
        string embedding_version
    }
    METRIC_DEFINITIONS {
        bigint metric_id PK
        string metric_name UK
        string period_type
        string formula
    }
    XBRL_MAPPINGS {
        bigint mapping_id PK
        bigint metric_id FK
        string taxonomy
        string xbrl_tag
        string mapping_version
    }
```

### Additional storage fields and tables

- `filings`: raw file path/hash, primary document, amendment relationship, fiscal year and period when known.
- `financial_facts`: taxonomy, filed date, source fact key, fiscal year/period, dimensions if available, decimals/precision when available, reported versus derived indicator and lineage. Point-in-time facts may have a null period start.
- `document_chunks`: stable chunk key, heading path, position/offsets, source URL, vector embedding, `tsvector`, content hash, chunker version and embedding model version.
- `metric_definitions`: canonical unit, statement category, formula version and sign convention.
- `xbrl_mappings`: company-specific overrides, applicability dates, priority and validation status.
- `query_logs`: request ID, tools, latency, status and errors.
- `evaluation_results`: question ID, configuration, predictions, evidence and metrics.
- `ingestion_logs`: run ID, source, timing, record counts, warnings and status.

Use PostgreSQL `NUMERIC` for exact financial values; use `Decimal` for monetary arithmetic where appropriate. Store normalized currency separately from the presentation scale; display millions or billions only at the interface. Create indexes on company/accession, metric/period, filing dates and section; add GIN for full-text search and a suitable vector index after measuring retrieval needs.

## Canonical metrics

| Statement | Metrics |
|---|---|
| Income statement | Revenue, cost of revenue, gross profit, operating income, net income, R&D, SG&A, earnings per share |
| Balance sheet | Assets, liabilities, equity, cash and cash equivalents, current assets, current liabilities, total debt |
| Cash flow | Operating, investing and financing cash flow, capital expenditures, free cash flow (derived) |

Tag mappings must be validated in context; illustrative candidates include `RevenueFromContractWithCustomerExcludingAssessedTax`, `SalesRevenueNet`, `Revenues`, `NetIncomeLoss`, `Assets`, `Liabilities`, `StockholdersEquity`, `NetCashProvidedByUsedInOperatingActivities` and `PaymentsToAcquirePropertyPlantAndEquipment`. These are not universal mappings or a substitute for filing reconciliation.

## Derived metrics

| Metric | Definition |
|---|---|
| Revenue growth | (current revenue − previous revenue) / previous revenue |
| Gross margin | gross profit / revenue |
| Operating margin | operating income / revenue |
| Net margin | net income / revenue |
| ROA | net income / average total assets |
| ROE | net income / average shareholders' equity |
| Debt-to-equity | total debt / shareholders' equity |
| Current ratio | current assets / current liabilities |
| Free cash flow | operating cash flow − positive capital expenditure outflow |
| CAGR | (ending value / beginning value)^(1/n) − 1 |

`n` is the number of elapsed annual intervals (FY2021 to FY2025 = 4). Define debt consistently; distinguish interest-bearing debt from total liabilities. Do not calculate growth with a zero base; flag negative-base growth as potentially misleading and define a policy. CAGR requires a positive beginning value and a compatible ending value; abstain from unsupported cases. Report ratios with their denominator and period. Average assets/equity require compatible opening and closing balances. Do not annualize quarterly returns silently. Distinguish percent change from percentage-point margin changes.

## Fiscal normalization and restatement policy

Keep original reported facts. Never choose a fact solely by its FY/FP label: later filings can include historical comparative periods. Select by exact date interval, unit, context, form and accession. For the default view, choose the latest eligible reported vintage for the requested period, with a deterministic documented priority; for point-in-time research use only filings available on or before `as_of`. Preserve the source of prior values and flag restatements or conflicts.

Distinguish flow metrics (duration) from stock metrics (instant). Derive standalone Q2/Q3/Q4 flow values from cumulative values only when periods, fiscal year, units, contexts and vintage are compatible. Never subtract balance-sheet snapshots to obtain a quarterly balance. Do not invent missing quarters or aggregate incompatible metrics. For cross-company comparisons, display actual fiscal end dates; warn on materially different periods and defer calendarization until sufficient data is available.

## Quality checks

- Required keys and stable lineage; no orphaned filings or facts.
- Uniqueness on source fact identity; preserve legitimate alternative vintages.
- Valid dates, period lengths, currency, units, taxonomy and context.
- Accounting reconciliation where compatible (assets versus liabilities plus equity; gross profit versus revenue minus cost of revenue).
- Sample reconciliations against original statements.
- Missingness and mapping coverage by company, metric and period.
- Ingestion idempotency, stale data, parser failures and chunk citation coverage.

Flag discrepancies for review rather than silently modifying original facts.
