#!/usr/bin/env pwsh
# Run graph tests (PowerShell wrapper for Windows compatibility)

$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\..\backend"

Write-Host "==> Running graph tests (turn pipeline with golden utterances)" -ForegroundColor Cyan
python -m pytest tests/graph/ -v --tb=short

exit $LASTEXITCODE
