# FinSight demo walkthrough

Generated: 2026-12-01T22:12Z
Target: `http://127.0.0.1:8000`

## 1. Health

```json
{"status": "ok", "service": "finsight-api", "version": "0.7.0", "database": "ok", "companies": 2}
```

## 2. Company overview

```json
{"companies": [{"ticker": "AAPL", "cik": "0000320193", "company_name": "Apple Inc.", "industry": "Electronic Computers", "fiscal_years": [2020, 2021, 2022, 2023, 2024, 2025]}, {"ticker": "MSFT", "cik": "0000789019", "company_name": "MICROSOFT CORP", "industry": "Services-Prepackaged Software", "fiscal_years": [2020, 2021, 2022, 2023, 2024, 2025]}]}
```

## 3. Compare net margin FY2024

```json
{"metrics": ["net_margin"], "periods": [2024], "companies": ["AAPL", "MSFT"], "cells": [{"ticker": "AAPL", "metric": "net_margin", "fiscal_year": 2024, "value": "0.2397125576994386691728361911", "unit": "ratio", "period_end": "2024-09-28", "fact_id": null, "status": "ok", "warning": null}, {"ticker": "MSFT", "metric": "net_margin", "fiscal_year": 2024, "value": "0.3595597294408498625174402950", "unit": "ratio", "period_end": "2024-06-30", "fact_id": null, "status": "ok", "warning": null}], "calculations": [{"calculation_id": "8b5351e81091fe07", "formula": "net_income / revenue", "result": "0.2397125576994386691728361911", "unit": "ratio", "inputs": {"net_income": "93736000000.000000", "revenue": "391035000000.000000"}, "fact_ids": [582, 818], "rounding": "DECIMAL_exact", "status": "ok", "warning": null}, {"calculation_id": "ead71067bfaa4976", "formula": "net_income / revenue", "result": "0.3595597294408498625174402950", "unit": "ratio", "inputs": {"net_income": "88136000000.000000", "revenue": "245122000000.000000"}, "fact_ids": [1626, 1882], "rounding": "DECIMAL_exact", "status": "ok", "warning": null}], "warnings": []}
```

## 4. Assistant: why did revenue change?

```json
{"request_id": "3d4659a0-2fa5-4246-8f6a-76e63a7a9588", "answer": "Intent: hybrid. Verification: verified.\n\nFinancial findings\n- AAPL FY2024 revenue: $391.04B (fact_id=818, accession=0000320193-26-000026)\n\nDisclosure evidence\n- [1] AAPL 10-Q mda accession=0000320193-24-000069 passage_id=280\n  Management\u2019s Discussion and Analysis of Financial Condition and Results of Operations\nThis Item and other sections of this Quarterly Report on Form 10-Q (\u201cForm 10-Q\u201d) contain forward-looking statements, within the meaning of the Private Securities Litigation Reform Act of 1995, that involve risks and uncertainties. Forward-looking statements provide current expectations of future events based on certain assumptions and include any statement that does not directly relate to any historical or curr\u2026\n  source: https://www.sec.gov/Archives/edgar/data/320193/000032019324000069/0000320193-24-000069-index.html\n\nWarnings\n- Keyword search returned no hits; using vector ranking only.", "companies": ["AAPL"], "period": "FY2024\u2013FY2024", "financial_metrics": [], "calculations": [], "citations": [{"passage_id": 280, "ticker": "AAPL", "form": "10-Q", "accession": "0000320193-24-000069", "fiscal_year": 2024, "filed_at": "2024-05-03", "section": "mda", "source_anchor": "filing:8|section:mda|span:0-2796|h:a9b290e82a4d", "source_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019324000069/0000320193-24-000069-index.html", "excerpt": "Management\u2019s Discussion and Analysis of Financial Condition and Results of Operations\nThis Item and other sections of this Quarterly Report on Form 10-Q (\u201cForm 10-Q\u201d) contain forward-looking statements, within the meaning of the Private Securities Litigation Reform Act of 1995, that involve risks and uncertainties. Forward-looking statements provide current expectations of future events based on certain assumptions and include any statement that does not directly relate to any historical or curr\u2026", "score": 0.4857142857142857, "rank": 1}], "tools_used": ["query_planner", "get_financial_metric", "get_income_statement", "search_disclosures", "evidence_verifier", "response_generator"], "verification_status": "verified", "warnings": ["Keyword search returned no hits; using vector ranking only."], "intent": "hybrid", "metrics": ["revenue"], "periods": [2024]}
```

## 5. Figures

- `reports/figures/overview-dashboard.png`
- `reports/figures/comparison-and-assistant.png`
- `reports/figures/baseline-accuracy.svg`
