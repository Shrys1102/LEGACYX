#!/usr/bin/env sh
set -eu

if [ $# -lt 1 ]; then
    echo "Usage: $0 <backup-directory>" >&2
    exit 1
fi

BACKUP_DIR="$1"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
PG_SERVICE="${POSTGRES_SERVICE:-postgres}"
PG_USER="${POSTGRES_USER:-legacyx}"
PG_DB="${POSTGRES_DB:-legacyx}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -f "$BACKUP_DIR/SHA256SUMS.txt" ]; then
    (cd "$BACKUP_DIR" && sha256sum -c SHA256SUMS.txt)
fi

cd "$REPO_ROOT"
CID="$(docker compose -f "$COMPOSE_FILE" ps -q "$PG_SERVICE")"
docker cp "$BACKUP_DIR/database.dump" "${CID}:/tmp/legacyx_restore.dump"
docker compose -f "$COMPOSE_FILE" exec -T "$PG_SERVICE" pg_restore -U "$PG_USER" -d "$PG_DB" --clean --if-exists --no-owner /tmp/legacyx_restore.dump
docker compose -f "$COMPOSE_FILE" exec -T "$PG_SERVICE" rm -f /tmp/legacyx_restore.dump

[ -f "$BACKUP_DIR/uploads.tar.gz" ] && tar -xzf "$BACKUP_DIR/uploads.tar.gz" -C "$REPO_ROOT"
[ -f "$BACKUP_DIR/generated.tar.gz" ] && tar -xzf "$BACKUP_DIR/generated.tar.gz" -C "$REPO_ROOT"

docker compose -f "$COMPOSE_FILE" run --rm db-migrate
echo "Restore completed successfully."
