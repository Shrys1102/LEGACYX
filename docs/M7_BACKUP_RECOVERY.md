# LEGACYX — M7 Backup, Recovery & Storage Retention Guide

## 1. Persistent Data Assets

| Asset | Location | Retention Default | Notes |
| :--- | :--- | :--- | :--- |
| PostgreSQL Metadata, Rules, Audit Ledger, Repair Versions | Docker volume `legacyx_pgdata` (`/var/lib/postgresql/data`) | Indefinite (`AUDIT_RETENTION_DAYS=0`) | Never reset on container restart; never bind `down -v` |
| Uploaded Legacy COBOL Sources | Host bind `./uploads` (`/app/uploads`) | Indefinite | Content-hashed, immutable per ingestion |
| Versioned Java Artifacts (`v1`, `v2`, `v3`, ...) | Host bind `./generated` (`/app/generated`) | Indefinite (`ARTIFACT_RETENTION_DAYS=0`, `REPAIR_VERSION_RETENTION_COUNT=0`) | Never deleted during migrations or cleanup |

## 2. Backup Procedure

### Windows PowerShell
```powershell
.\scripts\backup.ps1 -ComposeFile docker-compose.prod.yml
```
### Linux / macOS Shell
```sh
COMPOSE_FILE=docker-compose.prod.yml ./scripts/backup.sh
```

Each backup creates a timestamped directory under `backups/legacyx_backup_<YYYYMMDD_HHMMSS>/` containing:
- `database.dump` (PostgreSQL custom-format dump via `pg_dump -F c`)
- `uploads.zip` / `uploads.tar.gz`
- `generated.zip` / `generated.tar.gz`
- `SHA256SUMS.txt` integrity verification manifest

## 3. Restoration Procedure

1. Ensure the database container is healthy (`docker compose -f docker-compose.prod.yml up -d postgres`).
2. Run the restore script pointing at the verified backup directory:
```powershell
.\scripts\restore.ps1 -BackupDir .\backups\legacyx_backup_<TIMESTAMP> -ComposeFile docker-compose.prod.yml
```
3. The restore script verifies `SHA256SUMS.txt`, executes `pg_restore --clean --if-exists --no-owner`, restores `uploads/` and `generated/`, and executes `db-migrate` (`python -m app.db.migration_check --upgrade`) to validate Alembic head alignment non-destructively.

## 4. Storage Health Monitoring

`GET /api/v1/health/ready` and `GET /api/v1/system/info` verify write access to `UPLOAD_STORAGE_DIR` and `GENERATED_STORAGE_DIR` and check free disk capacity against `STORAGE_MIN_FREE_MB` (`100` MB default).
