#!/usr/bin/env bash
# Run on the server, inside the repository: ./infra/deploy.sh
# CI sets DEPLOY_SHA to deploy the commit that passed its checks.
set -euo pipefail
cd "$(dirname "$0")/.."

test -f .env || { echo 'Missing .env on the server' >&2; exit 1; }
test "$(git branch --show-current)" = main || { echo 'Deploy from the main branch' >&2; exit 1; }
test -z "$(git status --porcelain --untracked-files=no)" || { echo 'Tracked files have local changes' >&2; exit 1; }

git fetch origin main
if [ -n "${DEPLOY_SHA:-}" ]; then
  git cat-file -e "${DEPLOY_SHA}^{commit}"
  git merge-base --is-ancestor "$DEPLOY_SHA" origin/main || { echo 'Deploy commit is not on origin/main' >&2; exit 1; }
  git merge-base --is-ancestor HEAD "$DEPLOY_SHA" || { echo 'Server is ahead of the requested commit' >&2; exit 1; }
  git merge --ff-only "$DEPLOY_SHA"
else
  git merge --ff-only origin/main
fi

export COMMIT_SHA="$(git rev-parse --short=12 HEAD)"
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
