#!/usr/bin/env bash
# Run on the server after syncing the release files.
# CI sets DEPLOY_SHA to the commit that passed its checks.
set -euo pipefail
cd "$(dirname "$0")/.."

test -f .env || { echo 'Missing .env on the server' >&2; exit 1; }
if [ -z "${DEPLOY_SHA:-}" ] && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  DEPLOY_SHA="$(git rev-parse HEAD)"
fi
[[ "${DEPLOY_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo 'Set DEPLOY_SHA to the full checked commit hash' >&2; exit 1; }

export COMMIT_SHA="${DEPLOY_SHA:0:12}"
export COMPOSE_PARALLEL_LIMIT="${COMPOSE_PARALLEL_LIMIT:-1}"
docker compose --profile web up -d --build
web_port="$(docker compose --profile web port web 80)"
web_port="${web_port##*:}"
test -n "$web_port" || { echo 'Web HTTP port was not published' >&2; exit 1; }
for _ in $(seq 30); do
  if health="$(curl -fsS http://127.0.0.1:8000/health 2>/dev/null)" &&
     grep -Fq "\"commit\":\"${COMMIT_SHA}\"" <<< "$health"; then
    echo "$health"
    # An event without our key must reach the backend and be refused. An empty 200 means events get lost.
    code="$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' \
      -d '{"run_id":"R-0","n":0,"kind":"CONNECTION_CHECK","at":"2027-01-01T23:00:00+06:00"}' "http://127.0.0.1:${web_port}/events")"
    [ "$code" = 401 ] && exit 0
    echo "Caddy does not pass events to the backend: expected 401, got ${code}. Check SITE_ADDRESS." >&2
    exit 1
  fi
  sleep 1
done
echo "The api did not become healthy. Look at: docker compose logs api" >&2
exit 1
