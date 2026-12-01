# Operations guide

## Local startup

```bash
./scripts/setup.sh
# edit .env
finsight-db upgrade          # empty database
# OR, if tables already exist from prepare_database:
#   alembic stamp head
finsight-ingest
finsight-index
finsight-serve --host 127.0.0.1 --port 8000
./scripts/smoke_test.sh
```

Dashboard: http://127.0.0.1:8000/dashboard  
Health: http://127.0.0.1:8000/api/v1/health  
Ready: http://127.0.0.1:8000/api/v1/ready  
Metrics: http://127.0.0.1:8000/api/v1/metrics

## Docker Compose

Requires Docker Engine with the Compose plugin (`docker compose version`).

```bash
cp .env.example .env
# set SEC_USER_AGENT
docker compose up -d --build
docker compose run --rm ingest
docker compose exec api finsight-index
./scripts/smoke_test.sh
```

Compose services: `db`, `migrate`, `api`, optional profile `tools` service `ingest`.

## Evaluation

```bash
PYTHONPATH=src python -m evaluation.run_evaluation
# or: finsight-eval
```

Reports land in `reports/`. Figures land in `reports/figures/`.

## Demo transcript

With the API running:

```bash
./scripts/demo_walkthrough.sh
```

Writes `reports/demo_walkthrough.md`.

## Secrets

- Keep credentials in `.env` only.
- `.env.example` has placeholders; never commit real keys.
- Structured logs redact keys named `password`, `token`, `api_key`, etc.
- Set `LOG_JSON=true` in containers for machine-readable request logs (`request_id`, latency, tool names).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `INGEST_DATABASE_URL is not set` | Copy `.env.example` → `.env` |
| Alembic fails creating existing tables | `alembic stamp head` on already-bootstrapped DBs |
| SEC HTTP 403 | Set a real contact in `SEC_USER_AGENT` |
| Empty search results | Run `finsight-index` after ingest |
| Docker Compose missing | Install/enable the Compose plugin; files still build with `docker build` |
| Port 8000 in use | `finsight-serve --port 8001` |
| Live pytest skipped | Expected on empty CI DB; seed with ingest locally |

## CI

GitHub Actions workflow: `.github/workflows/ci.yml`  
Runs lint (critical Ruff rules), Alembic migrate against Postgres, pytest, and a Docker image build. Live data assertions skip when the pilot companies are absent.
