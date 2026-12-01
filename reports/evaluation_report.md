# Week 6 evaluation report

Benchmark: `benchmark_200.jsonl` with **200** questions across six task types.

Baselines:

- `llm_only`: disabled by policy (no paid model API); always abstains
- `rag_only`: FAISS-style / FTS disclosure retrieval only
- `sql_only`: PostgreSQL reported facts and deterministic ratios only
- `hybrid`: Week-4 orchestration over SQL + retrieval + verifier

## Aggregate results

| Baseline | N | Accuracy | Abstain rate | Citation validity | Avg latency (ms) | Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|
| llm_only | 200 | 6.0% | 100.0% | 0% | 0 | 0.00 |
| rag_only | 200 | 9.5% | 20.5% | 98% | 40 | 0.00 |
| sql_only | 200 | 92.0% | 11.0% | 87% | 5 | 0.00 |
| hybrid | 200 | 97.5% | 5.5% | 94% | 24 | 0.00 |

## Figures

- `reports/figures/overview-dashboard.png`
- `reports/figures/comparison-and-assistant.png`
- `reports/figures/dashboard-fullpage.png`
- `reports/figures/revenue-trend.svg`
- `reports/figures/net-margin-comparison.svg`
- `reports/figures/baseline-accuracy.svg`
- `reports/figures/baseline-latency.svg`

## Limitations

- Pilot universe is AAPL and MSFT only.
- No paid LLM was used, so the LLM-only baseline is an explicit abstention stub.
- Qualitative scoring uses term presence in retrieved text, not full entailment judgments.
- Hybrid answers may format dollars in billions; scoring accepts raw and scaled forms.
