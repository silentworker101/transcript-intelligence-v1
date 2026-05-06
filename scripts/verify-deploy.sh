#!/usr/bin/env bash
# Smoke-test a deployed Transcript Intelligence dashboard.
#
# Usage:  ./scripts/verify-deploy.sh https://your-app.vercel.app
#
set -euo pipefail
BASE="${1:?usage: verify-deploy.sh <base-url>}"
MEETING="01KQ03B0303900521BB089CA"

check() {
  local path="$1"
  local code
  code=$(curl -sS -o /dev/null -w "%{http_code}" "${BASE}${path}")
  if [[ "$code" == "200" ]]; then
    printf "  OK    %3s   %s\n" "$code" "$path"
  else
    printf "  FAIL  %3s   %s\n" "$code" "$path" >&2
    exit 1
  fi
}

echo "Checking pages..."
check "/"
check "/by-type"
check "/customers"
check "/topics"
check "/insights"
check "/transcript/${MEETING}"

echo
echo "Checking chat API..."
resp=$(curl -sS -X POST "${BASE}/api/chat" \
  -H "content-type: application/json" \
  -d "{\"meetingId\":\"${MEETING}\",\"messages\":[{\"role\":\"user\",\"content\":\"In one sentence, what was decided?\"}]}")
echo "  ${resp:0:200}..."

echo
echo "All checks passed."
