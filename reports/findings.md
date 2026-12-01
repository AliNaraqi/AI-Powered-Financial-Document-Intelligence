# Week 6 findings

Hybrid accuracy: **97.5%** on 200 predictions.
SQL-only accuracy: **92.0%**.
RAG-only accuracy: **9.5%**.
LLM-only accuracy: **6.0%** (forced abstention; cost $0).

## Top error categories

- `llm_only:value_mismatch`: 152
- `rag_only:value_mismatch`: 152
- `llm_only:comparison_mismatch`: 20
- `rag_only:comparison_mismatch`: 20
- `llm_only:retrieval_miss`: 10
- `sql_only:retrieval_miss`: 10
- `llm_only:hybrid_incomplete`: 6
- `sql_only:hybrid_incomplete`: 6
- `rag_only:hybrid_incomplete`: 4
- `rag_only:retrieval_miss`: 3
- `hybrid:retrieval_miss`: 2
- `hybrid:should_abstain`: 2

## Interpretation

- SQL-only is strong on reported numerical facts and weak on qualitative questions.
- RAG-only can surface disclosures but does not reliably recover exact audited figures.
- Hybrid is the only baseline that combines verified numbers with cited passages.
- Public FinQA / FinanceBench style items were not mixed into the scored set; keep them separate if added later.
