#!/usr/bin/env pwsh
# Run all tests (unit + graph)

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Green
Write-Host "Voice Khata — Full Test Suite" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""

& "$PSScriptRoot\test-unit.ps1"
$unitResult = $LASTEXITCODE

Write-Host ""
& "$PSScriptRoot\test-graph.ps1"
$graphResult = $LASTEXITCODE

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
if ($unitResult -eq 0 -and $graphResult -eq 0) {
    Write-Host "ALL TESTS PASSED ✓" -ForegroundColor Green
    exit 0
} else {
    Write-Host "SOME TESTS FAILED" -ForegroundColor Red
    if ($unitResult -ne 0) { Write-Host "  - Unit tests: FAILED" -ForegroundColor Red }
    if ($graphResult -ne 0) { Write-Host "  - Graph tests: FAILED" -ForegroundColor Red }
    exit 1
}
