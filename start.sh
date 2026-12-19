#!/bin/bash
# Container entrypoint for Render. Any failure stops the start (no hidden errors).
set -euo pipefail

echo "==> Applying database migrations"
python manage.py migrate --noinput

# One-time admin creation (Render Free has no shell). Set BOOTSTRAP_ADMIN=true
# for the first deploy only, then set it back to false.
if [ "${BOOTSTRAP_ADMIN:-false}" = "true" ]; then
    echo "==> Bootstrapping admin account"
    python manage.py bootstrap_admin
fi

echo "==> Starting Gunicorn on port ${PORT:-8000}"
exec gunicorn foodonline_main.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --worker-class gthread \
    --workers "${WEB_CONCURRENCY:-1}" \
    --threads 4 \
    --timeout 120 \
    --graceful-timeout 30 \
    --access-logfile - \
    --error-logfile - \
    --log-level info
