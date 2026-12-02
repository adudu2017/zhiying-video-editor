#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v docker >/dev/null || { echo 'Docker is required on this server.'; exit 1; }
docker compose version >/dev/null
if [ ! -f .env ]; then
  python3 deploy/bootstrap.py
fi
docker compose config --quiet
docker compose up -d --build
for attempt in $(seq 1 30); do
  if curl --fail --silent http://127.0.0.1:8088/healthz; then
    printf '\nApplication is healthy on loopback port 8088.\n'
    exit 0
  fi
  sleep 2
done
echo 'Health check did not pass. Inspect docker compose logs --tail 50.'
exit 1
