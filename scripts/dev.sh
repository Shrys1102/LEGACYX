#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cleanup() {
  trap - EXIT INT TERM
  kill 0 || true
}
trap cleanup EXIT INT TERM

(
  cd "$REPO_ROOT/backend"
  uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
) &

(
  cd "$REPO_ROOT/frontend"
  npm run dev -- --host 127.0.0.1 --port 5173
) &

wait
