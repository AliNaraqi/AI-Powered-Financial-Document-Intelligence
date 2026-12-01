# API and user interface specification

[Back to README](../README.md)

## FastAPI endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/chat` | Financial AI assistant |
| GET | `/api/v1/companies` | List supported companies and coverage |
| GET | `/api/v1/companies/{ticker}/financials` | Retrieve financial statements |
| GET | `/api/v1/companies/{ticker}/ratios` | Retrieve derived ratios |
| POST | `/api/v1/compare` | Compare companies and periods |
| POST | `/api/v1/search` | Search financial disclosures |
| GET | `/api/v1/filings/{id}` | Filing metadata and source |
| GET | `/api/v1/health` | Service health |

Support fiscal period and `as_of` filters, validated company and metric identifiers, pagination for listing/search routes and structured errors. Use FastAPI's generated OpenAPI documentation. Reject oversized requests and apply configurable timeouts and rate limits.

### Example chat request

```json
{
  "question": "Compare Apple and Microsoft revenue and operating margins over FY2023–FY2025 and explain their reported growth drivers.",
  "companies": ["AAPL", "MSFT"],
  "periods": ["FY2023", "FY2024", "FY2025"],
  "as_of": null
}
```

### Example response contract

This is a schema illustration, not an actual financial answer or verified result.

```json
{
  "request_id": "example-request",
  "answer": "Analysis will be generated from verified facts and passages.",
  "companies": ["AAPL", "MSFT"],
  "period": "FY2023–FY2025",
  "financial_metrics": [],
  "calculations": [],
  "citations": [],
  "tools_used": [],
  "verification_status": "not_verified",
  "warnings": ["Illustrative response only; no data retrieved."]
}
```

### Structured response fields

| Object | Required information |
|---|---|
| Financial fact | fact ID, ticker, canonical metric, value, unit, period start/end, filing citation |
| Calculation | calculation ID, formula, inputs/fact IDs, result, unit, rounding convention |
| Citation | evidence ID, company, filing form, accession, filing date, section or tag, URL, anchor when available |
| Tool call | tool name, status, latency; sanitized details for debug views |
| Warning | stable code, human-readable explanation and affected metric/period |

Suggested verification states: `verified`, `partially_verified`, `insufficient_evidence`, `not_verified`. Do not mark a response as verified solely because a citation exists.

## Streamlit interface

| Page | Main components |
|---|---|
| Company overview | Company/period selectors, KPI cards, revenue and income trends, statement tabs, source links |
| Company comparison | Multi-company selection, normalized units, growth/margin plots, actual fiscal dates, CSV export |
| AI assistant | Chat, example prompts, answer summary, tables, charts, evidence links, calculations, warning messages |
| Filing explorer | Company/form/section filters, keyword search, snippets, filing metadata and original source links |

### Dashboard wireframe

```text
+------------------------------------------------------------------+
| FinSight AI        Overview | Comparison | Assistant | Filings   |
+------------------------------------------------------------------+
| Company [select]   Period [select]   Data as of [date]             |
+----------------+----------------+----------------+----------------+
| Revenue        | Net income     | Operating      | Free cash flow |
| Value + YoY    | Value + YoY    | margin         | Value + YoY    |
+----------------+----------------+----------------+----------------+
| Revenue and profitability trends                                 |
| [Interactive time-series chart]                                  |
+------------------------------------------------------------------+
| Company comparisons                                              |
| [Bar chart / data table / actual fiscal period dates]             |
+------------------------------------------------------------------+
| AI insights                                                      |
| Evidence-backed explanation, calculation details and citations    |
+------------------------------------------------------------------+
```

Render monetary scales and reporting dates explicitly. Label percentage versus percentage-point changes. Do not display missing values as zero. Include an expandable source panel with a link to the original filing. Distinguish management attribution from the assistant's interpretation. Charts must use actual verified database results, not LLM-generated example numbers.

## End-to-end scenario

**Question:** Compare Apple and Microsoft over the past three indexed fiscal years, identify which has stronger revenue growth and profitability, and explain the key reported drivers.

1. Planner resolves companies, metrics, intent and years; interprets relative time using indexed coverage and states the selected dates.
2. Structured financial tool retrieves revenue, operating income, net income and relevant cash flow data.
3. Calculator produces year-over-year changes, operating/net margins and comparable growth metrics, preserving input lineage.
4. Retriever searches the relevant MD&A and financial notes for each company and year.
5. Verifier checks figures, period compatibility, citation existence and evidence support.
6. Response generator produces a concise summary, comparison table, optional chart and cited explanatory narrative. It discloses fiscal-year differences and evidence gaps.

## Failure behavior

| Situation | Expected response |
|---|---|
| Unsupported company | Explain supported universe; do not invent metrics |
| Missing metric | Return available data with explicit missingness |
| Different fiscal periods | Show actual dates and comparability warning |
| Conflicting vintages | Follow declared selection policy; identify conflict |
| Retrieval finds no explanation | Report the verified numerical trend without inventing causes |
| Service timeout | Return bounded error or verified partial answer |
