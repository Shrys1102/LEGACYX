param(
    [string]$ComposeFile = "docker-compose.prod.yml",
    [string]$PostgresService = "postgres",
    [string]$PostgresUser = $(if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "legacyx" }),
    [string]$PostgresDb = $(if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "legacyx" }),
    [string]$OutputDir = "backups"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupDir = Join-Path $RepoRoot (Join-Path $OutputDir "legacyx_backup_$Timestamp")

New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
Write-Host "Creating LEGACYX backup in $BackupDir..."

# 1. PostgreSQL custom-format dump inside running Compose postgres container (non-destructive)
$DumpPath = Join-Path $BackupDir "database.dump"
Push-Location $RepoRoot
try {
    docker compose -f $ComposeFile exec -T $PostgresService pg_dump -U $PostgresUser -d $PostgresDb -F c -f /tmp/legacyx_backup.dump
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump failed inside service '$PostgresService'."
    }
    $Cid = (docker compose -f $ComposeFile ps -q $PostgresService).Trim()
    if (-not $Cid) {
        throw "Could not resolve container ID for '$PostgresService'."
    }
    docker cp "${Cid}:/tmp/legacyx_backup.dump" $DumpPath
    docker compose -f $ComposeFile exec -T $PostgresService rm -f /tmp/legacyx_backup.dump | Out-Null

    # 2. Preserve uploaded COBOL sources & immutable generated Java/repair artifacts
    Compress-Archive -Path (Join-Path $RepoRoot "uploads") -DestinationPath (Join-Path $BackupDir "uploads.zip") -Force
    Compress-Archive -Path (Join-Path $RepoRoot "generated") -DestinationPath (Join-Path $BackupDir "generated.zip") -Force

    # 3. Record SHA-256 verification manifest
    $Manifest = Get-ChildItem -Path $BackupDir -File | ForEach-Object {
        $Hash = (Get-FileHash -Path $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$Hash  $($_.Name)"
    }
    Set-Content -Path (Join-Path $BackupDir "SHA256SUMS.txt") -Value $Manifest -Encoding UTF8
    Write-Host "Backup completed successfully: $BackupDir"
} finally {
    Pop-Location
}
