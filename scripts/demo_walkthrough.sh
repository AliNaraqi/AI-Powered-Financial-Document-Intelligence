#!/usr/bin/env bash
# Text demo transcript for portfolio evidence (no video recorder required).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"
OUT="${1:-$ROOT/reports/demo_walkthrough.md}"

{
  echo "# FinSight demo walkthrough"
  echo
  echo "Generated: $(date -u +%Y-%m-%dT%H:%MZ)"
  echo "Target: \`$BASE_URL\`"
  echo
  echo "## 1. Health"
  echo
  echo '```json'
  curl -fsS "$BASE_URL/api/v1/health"
  echo
  echo '```'
  echo
  echo "## 2. Company overview"
  echo
  echo '```json'
  curl -fsS "$BASE_URL/api/v1/companies"
  echo
  echo '```'
  echo
  echo "## 3. Compare net margin FY2024"
  echo
  echo '```json'
  curl -fsS -X POST "$BASE_URL/api/v1/compare" \
    -H 'content-type: application/json' \
    -d '{"companies":["AAPL","MSFT"],"metrics":["net_margin"],"periods":[2024]}'
  echo
  echo '```'
  echo
  echo "## 4. Assistant: why did revenue change?"
  echo
  echo '```json'
  curl -fsS -X POST "$BASE_URL/api/v1/chat" \
    -H 'content-type: application/json' \
    -d '{"question":"Why did Apple revenue change in FY2024?"}'
  echo
  echo '```'
  echo
  echo "## 5. Figures"
  echo
  echo "- \`reports/figures/overview-dashboard.png\`"
  echo "- \`reports/figures/comparison-and-assistant.png\`"
  echo "- \`reports/figures/baseline-accuracy.svg\`"
} >"$OUT"

echo "Wrote $OUT"
