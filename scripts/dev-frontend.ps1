# Start LEGACYX Frontend (Windows PowerShell)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location "$RepoRoot\frontend"

npm run dev -- --host 127.0.0.1 --port 5173
