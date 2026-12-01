# Data dictionary — week 1

This describes the local PostgreSQL database `finsight`. Values are stored as reported. The loader does not scale numbers into millions and does not fill a metric when no mapped tag is present.

## Selection rules

- A fact identity is the hash of taxonomy, tag, unit, dates, accession, form, filed date, and value. Loading the same filing again does not insert a second row.
- A later filing for the same metric and the same start and end dates is a newer vintage. `v_financial_facts_latest` keeps the newest filing, and uses the earlier tag in `configs/metrics.yaml` when two tags share that filing date.
- Company Facts puts the filing's fiscal year on every column, including comparisons. The loader keeps that year on the newest period end in the filing and moves earlier columns back by the number of years between the period ends.
- `period_basis` is `instant` when the fact has no start date, `annual` when the interval is about a year, `quarter` when it is about one quarter, and `ytd` when a 10-Q interval is cumulative. Year-to-date values are not relabeled as quarters.
- Free cash flow is defined in the metric registry and is not calculated in this phase.
- Amendments stay in the table. The latest filed date wins for the default view.

## Tables

| Table | Grain | Purpose |
|---|---|---|
| `companies` | One row per CIK | Ticker, legal name, SIC, and industry text from SEC submissions |
| `metric_definitions` | One row per canonical metric | Statement, duration or instant, unit, and formula text for derived metrics |
| `xbrl_mappings` | One row per metric, tag, and mapping version | Priority order used when more than one tag is present |
| `filings` | One row per accession | Form, period end, filed date, archive URL, local HTML path, and SHA-256 |
| `financial_facts` | One row per reported fact identity | Numeric value, unit, dates, fiscal labels, tag, and source accession |
| `document_chunks` | One row per filing section | Parsed 10-K or 10-Q section text |
| `passages` | One row per retrieval window | Chunk text, offsets, stable `source_anchor`, and FTS `search_vector`. Dense vectors live in FAISS, not in PostgreSQL |
| `ingestion_logs` | One row per company per run | Counts of new facts and warning totals |
| `quality_flags` | One row per check result | Missing annual facts and reconciliation gaps |

`v_financial_facts_latest` is the default read view. It contains only `reported` rows.

## Pilot coverage

Week 1 loads Apple (`0000320193`) and Microsoft (`0000789019`) for fiscal years 2021 through 2025. NVIDIA, Amazon, and Alphabet are listed in `configs/companies.yaml` with `pilot: false` and are not loaded.

Raw SEC responses are cached under `data/raw/sec/`. That directory is local only.
