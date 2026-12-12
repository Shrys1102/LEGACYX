param(
    [int]$WaitTimeout = 45,
    [switch]$VerifyOnly
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$Py = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    $Py = "python"
}

Push-Location (Join-Path $RepoRoot "backend")
try {
    $argsList = @("-m", "app.db.migration_check", "--wait-timeout", $WaitTimeout)
    if ($VerifyOnly) {
        $argsList += "--verify-only"
    } else {
        $argsList += "--upgrade"
    }
    & $Py @argsList
    if ($LASTEXITCODE -ne 0) {
        throw "Database migration gate failed with exit code $LASTEXITCODE."
    }
} finally {
    Pop-Location
}
