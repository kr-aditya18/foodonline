#!/usr/bin/env bash
# Run on the EC2 host from the repo root: ./deploy/deploy.sh
# Order: build -> database up -> migrate (must succeed) -> app up -> health check.
set -euo pipefail

COMPOSE="docker compose -f docker-compose.aws.yml"

[ -f .env ] || { echo "ERROR: .env is missing"; exit 1; }

echo "==> Deploying commit $(git rev-parse --short HEAD)"
# Remember the image currently running so you can roll back.
docker tag foodonline:aws foodonline:previous 2>/dev/null || true

echo "==> Building image"
$COMPOSE build web

echo "==> Starting database"
$COMPOSE up -d db

echo "==> Running migrations (one-off)"
$COMPOSE run --rm migrate

echo "==> Starting app and nginx"
$COMPOSE up -d web nginx

echo "==> Waiting for health"
for i in $(seq 1 30); do
    if curl -fsS http://127.0.0.1/health/ >/dev/null 2>&1; then
        echo "OK: /health/ responded"
        $COMPOSE ps
        exit 0
    fi
    sleep 3
done

echo "ERROR: /health/ did not respond. Recent web logs:"
$COMPOSE logs --tail=50 web
exit 1
