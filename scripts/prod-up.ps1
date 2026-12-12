param(
    [switch]$WithVerificationRunners,
    [string]$EnvFile = ".env"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")

Push-Location $RepoRoot
try {
    if (-not (Test-Path $EnvFile)) {
        throw "Missing '$EnvFile'. Copy '.env.example' to '.env' and configure production credentials first."
    }

    if ($WithVerificationRunners) {
        Write-Host "Building isolated COBOL and Java runner images..."
        docker compose -f docker-compose.verification.yml build
        if ($LASTEXITCODE -ne 0) { throw "Verification runner image build failed." }
    }

    Write-Host "Building and starting LEGACYX production stack..."
    docker compose --env-file $EnvFile -f docker-compose.prod.yml build
    if ($LASTEXITCODE -ne 0) { throw "Production Compose build failed." }

    docker compose --env-file $EnvFile -f docker-compose.prod.yml up -d
    if ($LASTEXITCODE -ne 0) { throw "Production Compose startup failed." }

    docker compose --env-file $EnvFile -f docker-compose.prod.yml ps
} finally {
    Pop-Location
}
