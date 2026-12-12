param(
    [Parameter(Mandatory = $true)]
    [string]$BackupDir,
    [string]$ComposeFile = "docker-compose.prod.yml",
    [string]$PostgresService = "postgres",
    [string]$PostgresUser = $(if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "legacyx" }),
    [string]$PostgresDb = $(if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "legacyx" })
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$ResolvedBackup = (Resolve-Path $BackupDir).Path

# Verify SHA-256 checksums before mutating any state
$SumsFile = Join-Path $ResolvedBackup "SHA256SUMS.txt"
if (Test-Path $SumsFile) {
    foreach ($Line in Get-Content $SumsFile) {
        if ($Line -match "^([a-fA-F0-9]{64})\s+(.+)$") {
            $Expected = $Matches[1].ToLowerInvariant()
            $FilePath = Join-Path $ResolvedBackup $Matches[2].Trim()
            if (-not (Test-Path $FilePath)) {
                throw "Missing backup file listed in SHA256SUMS.txt: $FilePath"
            }
            $Actual = (Get-FileHash -Path $FilePath -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($Actual -ne $Expected) {
                throw "Checksum mismatch for $($Matches[2]): expected $Expected, got $Actual"
            }
        }
    }
    Write-Host "Backup checksum manifest verified."
}

$DumpPath = Join-Path $ResolvedBackup "database.dump"
if (-not (Test-Path $DumpPath)) {
    throw "Required database dump not found: $DumpPath"
}

Push-Location $RepoRoot
try {
    $Cid = (docker compose -f $ComposeFile ps -q $PostgresService).Trim()
    if (-not $Cid) {
        throw "Postgres service '$PostgresService' must be running to restore."
    }

    docker cp $DumpPath "${Cid}:/tmp/legacyx_restore.dump"
    docker compose -f $ComposeFile exec -T $PostgresService pg_restore -U $PostgresUser -d $PostgresDb --clean --if-exists --no-owner /tmp/legacyx_restore.dump
    if ($LASTEXITCODE -ne 0) {
        throw "pg_restore failed with exit code $LASTEXITCODE."
    }
    docker compose -f $ComposeFile exec -T $PostgresService rm -f /tmp/legacyx_restore.dump | Out-Null

    if (Test-Path (Join-Path $ResolvedBackup "uploads.zip")) {
        Expand-Archive -Path (Join-Path $ResolvedBackup "uploads.zip") -DestinationPath $RepoRoot -Force
    }
    if (Test-Path (Join-Path $ResolvedBackup "generated.zip")) {
        Expand-Archive -Path (Join-Path $ResolvedBackup "generated.zip") -DestinationPath $RepoRoot -Force
    }

    # Ensure schema matches current Alembic head cleanly without deleting restored data
    docker compose -f $ComposeFile run --rm db-migrate
    Write-Host "Restore and Alembic head validation completed successfully."
} finally {
    Pop-Location
}
