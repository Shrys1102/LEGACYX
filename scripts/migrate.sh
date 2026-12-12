#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT/backend"

WAIT_TIMEOUT="${DB_WAIT_TIMEOUT:-45}"
MODE="--upgrade"
if [ "${1:-}" = "--verify-only" ]; then
    MODE="--verify-only"
fi

python -m app.db.migration_check --wait-timeout "$WAIT_TIMEOUT" "$MODE"
