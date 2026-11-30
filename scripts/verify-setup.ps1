#!/usr/bin/env pwsh
# Verify that the testing infrastructure is properly set up

$ErrorActionPreference = "Continue"
$allGood = $true

function Test-Item {
    param(
        [string]$Path,
        [string]$Description
    )
    if (Test-Path $Path) {
        Write-Host "[OK] $Description" -ForegroundColor Green
        return $true
    } else {
        Write-Host "[FAIL] $Description - NOT FOUND: $Path" -ForegroundColor Red
        return $false
    }
}

Write-Host "`nVerifying Testing Infrastructure Setup`n" -ForegroundColor Cyan

# Core files
Write-Host "Core Files:" -ForegroundColor Yellow
$allGood = (Test-Item "Makefile" "Makefile") -and $allGood
$allGood = (Test-Item "docker-compose.dev.yml" "docker-compose.dev.yml") -and $allGood
$allGood = (Test-Item "TESTING.md" "TESTING.md") -and $allGood
$allGood = (Test-Item "docs\testing-infrastructure.md" "docs/testing-infrastructure.md") -and $allGood

# PowerShell scripts
Write-Host "`nPowerShell Scripts:" -ForegroundColor Yellow
$allGood = (Test-Item "scripts\smoke.ps1" "scripts/smoke.ps1") -and $allGood
$allGood = (Test-Item "scripts\test-unit.ps1" "scripts/test-unit.ps1") -and $allGood
$allGood = (Test-Item "scripts\test-graph.ps1" "scripts/test-graph.ps1") -and $allGood
$allGood = (Test-Item "scripts\test-all.ps1" "scripts/test-all.ps1") -and $allGood

# Backend structure
Write-Host "`nBackend Structure:" -ForegroundColor Yellow
$allGood = (Test-Item "backend\tests\unit" "backend/tests/unit/") -and $allGood
$allGood = (Test-Item "backend\tests\graph" "backend/tests/graph/") -and $allGood
$allGood = (Test-Item "backend\tests\unit\conftest.py" "backend/tests/unit/conftest.py") -and $allGood
$allGood = (Test-Item "backend\tests\graph\conftest.py" "backend/tests/graph/conftest.py") -and $allGood
$allGood = (Test-Item "backend\app\clock.py" "backend/app/clock.py") -and $allGood

# Count test files
$unitTests = (Get-ChildItem "backend\tests\unit\test_*.py" -ErrorAction SilentlyContinue).Count
$graphTests = (Get-ChildItem "backend\tests\graph\test_*.py" -ErrorAction SilentlyContinue).Count

Write-Host "`nTest Files:" -ForegroundColor Yellow
if ($unitTests -gt 0) {
    Write-Host "[OK] Unit tests: $unitTests files" -ForegroundColor Green
} else {
    Write-Host "[FAIL] No unit test files found" -ForegroundColor Red
    $allGood = $false
}

if ($graphTests -gt 0) {
    Write-Host "[OK] Graph tests: $graphTests files" -ForegroundColor Green
} else {
    Write-Host "[FAIL] No graph test files found" -ForegroundColor Red
    $allGood = $false
}

# Claude integration
Write-Host "`nClaude Integration:" -ForegroundColor Yellow
$allGood = (Test-Item ".claude\commands\verify.md" ".claude/commands/verify.md") -and $allGood

# Updated files
Write-Host "`nUpdated Files:" -ForegroundColor Yellow
$allGood = (Test-Item "backend\app\config.py" "backend/app/config.py (fake_now field)") -and $allGood
$allGood = (Test-Item "backend\app\worker\__main__.py" "backend/app/worker/__main__.py (run-once)") -and $allGood
$allGood = (Test-Item "backend\pyproject.toml" "backend/pyproject.toml (pytest config)") -and $allGood

# Check for specific content
Write-Host "`nContent Verification:" -ForegroundColor Yellow

if (Select-String -Path "backend\app\config.py" -Pattern "fake_now" -Quiet) {
    Write-Host "[OK] config.py contains fake_now field" -ForegroundColor Green
} else {
    Write-Host "[FAIL] config.py missing fake_now field" -ForegroundColor Red
    $allGood = $false
}

if (Select-String -Path "backend\app\worker\__main__.py" -Pattern "--run-once" -Quiet) {
    Write-Host "[OK] worker __main__.py supports --run-once" -ForegroundColor Green
} else {
    Write-Host "[FAIL] worker __main__.py missing --run-once support" -ForegroundColor Red
    $allGood = $false
}

if (Select-String -Path "AGENTS.md" -Pattern "Testing enforcement" -Quiet) {
    Write-Host "[OK] AGENTS.md has Testing enforcement section" -ForegroundColor Green
} else {
    Write-Host "[FAIL] AGENTS.md missing Testing enforcement section" -ForegroundColor Red
    $allGood = $false
}

if (Select-String -Path "README.md" -Pattern "## Testing" -Quiet) {
    Write-Host "[OK] README.md has Testing section" -ForegroundColor Green
} else {
    Write-Host "[FAIL] README.md missing Testing section" -ForegroundColor Red
    $allGood = $false
}

if (Select-String -Path ".env.example" -Pattern "FAKE_NOW" -Quiet) {
    Write-Host "[OK] .env.example documents FAKE_NOW" -ForegroundColor Green
} else {
    Write-Host "[FAIL] .env.example missing FAKE_NOW" -ForegroundColor Red
    $allGood = $false
}

# Summary
Write-Host "`n========================================" -ForegroundColor Cyan
if ($allGood) {
    Write-Host "PASS: Testing infrastructure is properly set up!" -ForegroundColor Green
    exit 0
} else {
    Write-Host "FAIL: Some components are missing or incorrect" -ForegroundColor Red
    exit 1
}
