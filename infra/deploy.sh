#!/usr/bin/env bash
# Run on the server, inside the repository: ./infra/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
export COMMIT_SHA="$(git rev-parse --short HEAD)"
sed -i "s/^COMMIT_SHA=.*/COMMIT_SHA=${COMMIT_SHA}/" .env
docker compose --profile web up -d --build
for _ in $(seq 30); do
  if curl -fsS http://127.0.0.1:8000/health; then
    echo
    # An event without our key must reach the backend and be refused. An empty 200 means events get lost.
    code="$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' \
      -d '{"run_id":"R-0","n":0,"kind":"CONNECTION_CHECK","at":"2027-01-01T23:00:00+06:00"}' http://127.0.0.1/events)"
    [ "$code" = 401 ] && exit 0
    echo "Caddy does not pass events to the backend: expected 401, got ${code}. Check SITE_ADDRESS." >&2
    exit 1
  fi
  sleep 1
done
echo "The api did not become healthy. Look at: docker compose logs api" >&2
exit 1
