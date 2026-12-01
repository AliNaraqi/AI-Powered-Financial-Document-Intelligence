# FinSight

Local research tool for SEC filings.

**Stack:** Python · LangGraph-style orchestration · FAISS-style retrieval · PostgreSQL · stdlib API + HTML dashboard

No paid model or data API is required. Do not push this project to GitHub until you choose to.

## What is built

| Week | Status | Code |
|---|---|---|
| 1 Ingestion | Done | `src/ingestion/`, `src/database/` |
| 2 Analytics | Done | `src/analytics/` |
| 3 Retrieval | Done | `src/retrieval/` |
| 4 Orchestration | Done | `src/agents/` |
| 5 API + Dashboard | Done | `src/api/`, `app/dashboard.html` |
| 6 Evaluation | Done | `src/evaluation/`, `reports/` |
| 7 Deployment | Done | `Dockerfile`, `docker-compose.yml`, `alembic/` |

## Quick start

```bash
./scripts/setup.sh
# edit .env (database URL + SEC_USER_AGENT)
finsight-db upgrade          # empty DB
# alembic stamp head         # if schema already exists from earlier weeks
finsight-ingest
finsight-index
finsight-serve
./scripts/smoke_test.sh
```

Open [http://127.0.0.1:8000/dashboard](http://127.0.0.1:8000/dashboard).

### Docker

```bash
cp .env.example .env
docker compose up -d --build
docker compose run --rm ingest
docker compose exec api finsight-index
```

Ops details: [`docs/OPERATIONS.md`](docs/OPERATIONS.md).

## Useful commands

```bash
finsight-ask "What was Apple revenue in FY2024?"
finsight-eval
finsight-db current
curl -s http://127.0.0.1:8000/api/v1/health
curl -s http://127.0.0.1:8000/api/v1/metrics
curl -s -X POST http://127.0.0.1:8000/api/v1/chat \
  -H 'content-type: application/json' \
  -d '{"question":"Compare Apple and Microsoft net margin for FY2024"}'
./scripts/demo_walkthrough.sh
```

## Reports and figures

- Evaluation: `reports/evaluation_report.md`, `reports/findings.md`
- Figures: `reports/figures/`
- Demo transcript: `reports/demo_walkthrough.md` (after smoke/demo script)

Optional later installs only if you want FastAPI/Streamlit UIs:

```bash
pip install fastapi uvicorn streamlit plotly pandas
```

Field list: `docs/DATA_DICTIONARY.md`. Roadmap: `Plan/`.
