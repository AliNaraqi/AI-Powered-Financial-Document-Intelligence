#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"

echo "Health:"
curl -fsS "$BASE_URL/api/v1/health" | python3 -m json.tool

echo "Ready:"
curl -fsS "$BASE_URL/api/v1/ready" | python3 -m json.tool

echo "Metrics:"
curl -fsS "$BASE_URL/api/v1/metrics" | python3 -m json.tool

echo "Companies:"
curl -fsS "$BASE_URL/api/v1/companies" | python3 -m json.tool >/tmp/finsight_companies.json
python3 - <<'PY'
import json
data=json.load(open("/tmp/finsight_companies.json"))
tickers={row["ticker"] for row in data["companies"]}
assert "AAPL" in tickers and "MSFT" in tickers, tickers
print("companies ok:", sorted(tickers))
PY

echo "Chat:"
curl -fsS -X POST "$BASE_URL/api/v1/chat" \
  -H 'content-type: application/json' \
  -H "X-Request-Id: smoke-$(date +%s)" \
  -d '{"question":"What was Apple revenue in FY2024?"}' | python3 -m json.tool >/tmp/finsight_chat.json
python3 - <<'PY'
import json
data=json.load(open("/tmp/finsight_chat.json"))
assert data.get("answer"), data
assert data.get("verification_status"), data
print("chat ok:", data["verification_status"])
PY

echo "Smoke test passed against $BASE_URL"
