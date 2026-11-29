#!/usr/bin/env pwsh
# Run unit tests (PowerShell wrapper for Windows compatibility)

$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\..\backend"

Write-Host "==> Running unit tests" -ForegroundColor Cyan
python -m pytest tests/unit/ -v --tb=short

exit $LASTEXITCODE
