<#
.SYNOPSIS
    Generates an honest, non-secret LEGACYX M8 Release Readiness manifest and validates production deployment prerequisites.
#>
param(
    [string]$OutputPath = "docs/release_manifest.json",
    [switch]$StrictCompose
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

function Get-GitCommit {
    try {
        $sha = (& git rev-parse HEAD 2>$null)
        if ($LASTEXITCODE -eq 0 -and $sha) {
            return $sha.Trim()
        }
    } catch {}
    return "unavailable"
}

function Get-AppVersion {
    $pyproject = Join-Path $RepoRoot "backend/pyproject.toml"
    if (Test-Path $pyproject) {
        $match = Select-String -Path $pyproject -Pattern '^version\s*=\s*"([^"]+)"' | Select-Object -First 1
        if ($match) {
            return $match.Matches[0].Groups[1].Value
        }
    }
    return "0.1.0"
}

function Get-AlembicHead {
    $versionsDir = Join-Path $RepoRoot "backend/app/db/migrations/versions"
    if (Test-Path $versionsDir) {
        $latest = Get-ChildItem $versionsDir -Filter "*.py" | Sort-Object Name -Descending | Select-Object -First 1
        if ($latest) {
            $rev = Select-String -Path $latest.FullName -Pattern '^revision\s*(?::[^=]+)?=\s*"([^"]+)"' | Select-Object -First 1
            if ($rev) {
                return $rev.Matches[0].Groups[1].Value
            }
        }
    }
    return "unknown"
}

function Get-DockerImageInfo([string]$ImageName) {
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $id = (& docker image inspect $ImageName --format "{{.Id}}" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $id) {
            return @{
                present = $true
                id      = $id.Trim()
            }
        }
    } catch {} finally {
        $ErrorActionPreference = $prevPref
    }
    return @{
        present = $false
        id      = $null
    }
}

$dockerRunning = $false
$prevPrefRoot = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    & docker info 1>$null 2>$null
    if ($LASTEXITCODE -eq 0) { $dockerRunning = $true }
} catch {
    $dockerRunning = $false
} finally {
    $ErrorActionPreference = $prevPrefRoot
}

$composeValid = $null
if ($dockerRunning) {
    $prevSecret = $env:AUTH_SECRET_KEY
    $prevPg = $env:POSTGRES_PASSWORD
    $prevPgUser = $env:POSTGRES_USER
    $prevPgDb = $env:POSTGRES_DB
    $prevCors = $env:CORS_ORIGINS
    $prevPrefCfg = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if (-not $env:AUTH_SECRET_KEY) { $env:AUTH_SECRET_KEY = "release-check-placeholder-32-chars-min!" }
        if (-not $env:POSTGRES_PASSWORD) { $env:POSTGRES_PASSWORD = "release-check-pg-placeholder" }
        if (-not $env:POSTGRES_USER) { $env:POSTGRES_USER = "legacyx" }
        if (-not $env:POSTGRES_DB) { $env:POSTGRES_DB = "legacyx" }
        if (-not $env:CORS_ORIGINS) { $env:CORS_ORIGINS = "http://localhost:8080" }
        & docker compose -f docker-compose.prod.yml config --quiet 1>$null 2>$null
        $composeValid = ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $prevPrefCfg
        $env:AUTH_SECRET_KEY = $prevSecret
        $env:POSTGRES_PASSWORD = $prevPg
        $env:POSTGRES_USER = $prevPgUser
        $env:POSTGRES_DB = $prevPgDb
        $env:CORS_ORIGINS = $prevCors
    }
    if ($StrictCompose -and -not $composeValid) {
        throw "docker-compose.prod.yml validation failed."
    }
}

$prodComposeText = if (Test-Path "docker-compose.prod.yml") { Get-Content "docker-compose.prod.yml" -Raw } else { "" }

$manifest = [ordered]@{
    service               = "LEGACYX"
    milestone             = "M8"
    app_version           = Get-AppVersion
    generated_at_utc      = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    git_commit            = Get-GitCommit
    alembic_head          = Get-AlembicHead
    docker_daemon_running = $dockerRunning
    compose_prod_valid    = $composeValid
    images                = [ordered]@{
        cobol_runner = if ($dockerRunning) { Get-DockerImageInfo "legacyx-cobol-runner:latest" } else { @{ present = $false; id = $null } }
        java_runner  = if ($dockerRunning) { Get-DockerImageInfo "legacyx-java-runner:latest" } else { @{ present = $false; id = $null } }
    }
    security_posture      = [ordered]@{
        auth_enforced_in_prod_compose          = ($prodComposeText -match 'AUTH_ENABLED:\s*"?true"?')
        self_repair_approval_disabled_in_prod  = ($prodComposeText -match 'ALLOW_SELF_REPAIR_APPROVAL:\s*"?false"?')
        dev_bootstrap_disabled_in_prod         = ($prodComposeText -match 'ALLOW_DEV_BOOTSTRAP:\s*"?false"?')
        docker_sock_mounted_into_backend       = ($prodComposeText -match '(?m)^\s*-\s*[^#\r\n]*docker\.sock')
        tls_proxy_template_present             = (Test-Path "docker/nginx.tls.conf")
    }
}

$outFull = Join-Path $RepoRoot $OutputPath
$outDir = Split-Path -Parent $outFull
if (-not (Test-Path $outDir)) {
    New-Item -ItemType Directory -Path $outDir -Force | Out-Null
}
$json = $manifest | ConvertTo-Json -Depth 6
Set-Content -Path $outFull -Value $json -Encoding UTF8
Write-Output $json
