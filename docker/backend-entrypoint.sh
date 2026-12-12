#!/bin/sh
set -eu

if [ "${DB_WAIT_ON_START:-true}" = "true" ] && [ -n "${DATABASE_URL:-}" ]; then
    echo "Validating PostgreSQL readiness and Alembic schema head..."
    if [ "${AUTO_MIGRATE_ON_START:-false}" = "true" ]; then
        python -m app.db.migration_check --wait-timeout "${DB_WAIT_TIMEOUT:-45}" --upgrade
    else
        python -m app.db.migration_check --wait-timeout "${DB_WAIT_TIMEOUT:-45}" --verify-only
    fi
fi

exec uvicorn app.main:app \
    --host "${APP_HOST:-0.0.0.0}" \
    --port "${APP_PORT:-8000}" \
    --workers "${UVICORN_WORKERS:-2}" \
    --proxy-headers \
    --forwarded-allow-ips="*"
