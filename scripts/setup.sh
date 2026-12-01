#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example — set SEC_USER_AGENT contact email."
fi

python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"

echo "Next:"
echo "  1. Edit .env database URLs / SEC_USER_AGENT"
echo "  2. Start Postgres (local or: docker compose up -d db)"
echo "  3. finsight-db upgrade   # or: finsight-db bootstrap"
echo "  4. finsight-ingest && finsight-index"
echo "  5. finsight-serve"
echo "  6. scripts/smoke_test.sh"
