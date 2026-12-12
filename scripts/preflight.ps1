<#
.SYNOPSIS
    LEGACYX M5/M6 Windows Toolchain & Sandbox Preflight Check (Read-Only)
.DESCRIPTION
    Probes host binaries (Python, WSL2, Docker CLI/daemon, container images, JDK 21,
    javac, Maven, GnuCOBOL cobc, PostgreSQL) without installing or altering software.
#>

param(
    [switch]$Json
)

$ErrorActionPreference = "Continue"

function Probe-Command {
    param([string]$Name, [string[]]$VersionArgs, [string]$RequiredScope)
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $cmd) {
        return [ordered]@{
            tool           = $Name
            available      = $false
            path           = $null
            version        = $null
            required_scope = $RequiredScope
        }
    }
    $verOut = & $cmd.Source @VersionArgs 2>&1 | Out-String
    $firstLine = ($verOut -split "`r?`n" | Where-Object { $_.Trim() -ne "" } | Select-Object -First 1)
    return [ordered]@{
        tool           = $Name
        available      = $true
        path           = $cmd.Source
        version        = if ($firstLine) { $firstLine.Trim() } else { "detected" }
        required_scope = $RequiredScope
    }
}

$tools = @(
    (Probe-Command "python" @("--version") "Host Required (Backend API & Engine)"),
    (Probe-Command "docker" @("--version") "Host Required for Containerized M4/M5 Execution"),
    (Probe-Command "java" @("-version") "Container Supplied (Host Optional)"),
    (Probe-Command "javac" @("-version") "Container Supplied (Host Optional)"),
    (Probe-Command "mvn" @("-version") "Container Supplied (Host Optional)"),
    (Probe-Command "cobc" @("--version") "Container Supplied (Host Optional)"),
    (Probe-Command "psql" @("--version") "Host/Container Postgres Client")
)

$wslAvailable = $false
$wslStatusText = "wsl.exe not found"
$wslCmd = Get-Command "wsl" -ErrorAction SilentlyContinue
if ($wslCmd) {
    $rawWsl = (& $wslCmd.Source --status 2>&1 | Out-String) -replace "`0", ""
    if ($LASTEXITCODE -eq 0 -and $rawWsl -notmatch "not installed") {
        $wslAvailable = $true
    }
    $wslStatusText = (($rawWsl -split "`r?`n" | Where-Object { $_.Trim() -ne "" } | Select-Object -First 2) -join " ").Trim()
}

$dockerDaemonRunning = $false
$cobolImageReady = $false
$javaImageReady = $false
$dockerCmd = Get-Command "docker" -ErrorAction SilentlyContinue
if ($dockerCmd) {
    $daemonVer = & $dockerCmd.Source info --format "{{.ServerVersion}}" 2>$null
    if ($LASTEXITCODE -eq 0 -and $daemonVer) {
        $dockerDaemonRunning = $true
        & $dockerCmd.Source image inspect legacyx-cobol-runner:latest *> $null
        $cobolImageReady = ($LASTEXITCODE -eq 0)
        & $dockerCmd.Source image inspect legacyx-java-runner:latest *> $null
        $javaImageReady = ($LASTEXITCODE -eq 0)
    }
}

$backendVenvPython = Join-Path $PSScriptRoot "..\backend\.venv\Scripts\python.exe"
$envPresent = Test-Path (Join-Path $PSScriptRoot "..\.env")

$report = [ordered]@{
    os                    = [System.Environment]::OSVersion.VersionString
    wsl2_available        = $wslAvailable
    wsl2_detail           = $wslStatusText
    docker_daemon_running = $dockerDaemonRunning
    cobol_runner_image    = $cobolImageReady
    java_runner_image     = $javaImageReady
    sandbox_ready         = ($dockerDaemonRunning -and $cobolImageReady -and $javaImageReady)
    backend_venv_exists   = (Test-Path $backendVenvPython)
    env_file_present      = $envPresent
    tools                 = $tools
}

if ($Json) {
    $report | ConvertTo-Json -Depth 5
    exit 0
}

Write-Host "=== LEGACYX Windows Real-Toolchain Preflight ===" -ForegroundColor Cyan
Write-Host ("OS Platform           : {0}" -f $report.os)
Write-Host ("WSL2 Available        : {0} ({1})" -f $report.wsl2_available, $report.wsl2_detail)
Write-Host ("Docker Daemon Running : {0}" -f $report.docker_daemon_running)
Write-Host ("Image cobol-runner    : {0}" -f $report.cobol_runner_image)
Write-Host ("Image java-runner     : {0}" -f $report.java_runner_image)
Write-Host ("M5 Sandbox Ready      : {0}" -f $report.sandbox_ready)
Write-Host ("Backend .venv Ready   : {0}" -f $report.backend_venv_exists)
Write-Host ("Root .env Present     : {0}" -f $report.env_file_present)
Write-Host ""
$tools | ForEach-Object {
    [PSCustomObject]$_
} | Format-Table -AutoSize tool, available, version, required_scope, path
