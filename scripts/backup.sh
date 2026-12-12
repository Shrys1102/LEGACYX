#!/usr/bin/env sh
set -eu

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
PG_SERVICE="${POSTGRES_SERVICE:-postgres}"
PG_USER="${POSTGRES_USER:-legacyx}"
PG_DB="${POSTGRES_DB:-legacyx}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
BACKUP_DIR="$REPO_ROOT/backups/legacyx_backup_$STAMP"

mkdir -p "$BACKUP_DIR"
cd "$REPO_ROOT"

echo "Creating LEGACYX backup in $BACKUP_DIR..."
docker compose -f "$COMPOSE_FILE" exec -T "$PG_SERVICE" pg_dump -U "$PG_USER" -d "$PG_DB" -F c -f /tmp/legacyx_backup.dump
CID="$(docker compose -f "$COMPOSE_FILE" ps -q "$PG_SERVICE")"
docker cp "${CID}:/tmp/legacyx_backup.dump" "$BACKUP_DIR/database.dump"
docker compose -f "$COMPOSE_FILE" exec -T "$PG_SERVICE" rm -f /tmp/legacyx_backup.dump

tar -czf "$BACKUP_DIR/uploads.tar.gz" -C "$REPO_ROOT" uploads
tar -czf "$BACKUP_DIR/generated.tar.gz" -C "$REPO_ROOT" generated

(cd "$BACKUP_DIR" && sha256sum database.dump uploads.tar.gz generated.tar.gz > SHA256SUMS.txt)
echo "Backup completed successfully: $BACKUP_DIR"
