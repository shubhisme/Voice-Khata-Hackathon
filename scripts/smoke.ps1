#!/usr/bin/env pwsh
# Smoke test: boot the stack in mock mode, check it, tear it down (PowerShell version)
#
#   scripts/smoke.ps1            # build, boot, check, then down -v
#   $env:KEEP_UP=1; scripts/smoke.ps1  # leave the stack running

param(
    [string]$Project = "voice-khata-smoke",
    [string]$ApiUrl = "http://localhost:8000",
    [string]$WebUrl = "http://localhost:3000",
    [int]$TimeoutSeconds = 300
)

$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\.."

function Invoke-Compose {
    docker compose -p $Project @args
}

function Write-Step {
    param([string]$Message)
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Assert-Contains {
    param(
        [string]$Body,
        [string]$Needle,
        [string]$What
    )
    if ($Body -notmatch [regex]::Escape($Needle)) {
        throw "FAIL: $What - expected to find '$Needle'"
    }
    Write-Host "ok: $What" -ForegroundColor Green
}

function Wait-For {
    param([string]$Url)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $null = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            return
        } catch {
            Start-Sleep -Seconds 3
        }
    }
    throw "FAIL: timed out after ${TimeoutSeconds}s waiting for $Url"
}

function Get-FirstField {
    param(
        [string]$Json,
        [string]$Field
    )
    if ($Json -match "`"$Field`":\`"?(-?[0-9a-f-]+)") {
        return $matches[1]
    }
    return ""
}

try {
    Write-Step "Booting stack (project $Project, mock mode, no .env needed)"
    Invoke-Compose up --build -d

    Write-Step "Waiting for api health ($ApiUrl/healthz)"
    Wait-For "$ApiUrl/healthz"
    Write-Host "ok: api healthy" -ForegroundColor Green

    Write-Step "Checking /api/status on the api"
    $status = Invoke-RestMethod -Uri "$ApiUrl/api/status" -Method Get
    Assert-Contains ($status | ConvertTo-Json) '"integrations"' "status has integrations"
    Assert-Contains ($status | ConvertTo-Json) '"any_mock":true' "no keys means mock"

    Write-Step "Checking the web app ($WebUrl)"
    Wait-For "$WebUrl/"
    $landing = Invoke-WebRequest -Uri "$WebUrl/" -UseBasicParsing
    Assert-Contains $landing.Content "Voice Khata" "landing page loads"

    Write-Step "Demo login through the web proxy (feature 01)"
    $jar = New-TemporaryFile
    $session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
    $loginBody = @{ email = "sharma@demo.voicekhata.test"; password = "demo1234" } | ConvertTo-Json
    $login = Invoke-RestMethod -Uri "$WebUrl/api/auth/login" -Method Post -Body $loginBody -ContentType "application/json" -WebSession $session
    Assert-Contains ($login | ConvertTo-Json) '"Sharma General Store"' "seeded demo shop can log in"

    $me = Invoke-RestMethod -Uri "$WebUrl/api/auth/me" -Method Get -WebSession $session
    Assert-Contains ($me | ConvertTo-Json) '"sharma@demo.voicekhata.test"' "session cookie works via proxy"

    # Test protected route without cookie
    try {
        Invoke-RestMethod -Uri "$WebUrl/api/customers" -Method Get
        throw "Protected route without cookie should return 401"
    } catch {
        if ($_.Exception.Response.StatusCode.value__ -eq 401) {
            Write-Host "ok: protected route is 401 without a cookie" -ForegroundColor Green
        } else {
            throw
        }
    }

    # Logout
    Invoke-RestMethod -Uri "$WebUrl/api/auth/logout" -Method Post -Body "{}" -ContentType "application/json" -WebSession $session
    try {
        Invoke-RestMethod -Uri "$WebUrl/api/auth/me" -Method Get -WebSession $session
        throw "me after logout should return 401"
    } catch {
        if ($_.Exception.Response.StatusCode.value__ -eq 401) {
            Write-Host "ok: logout ends the session" -ForegroundColor Green
        } else {
            throw
        }
    }

    Write-Step "Checking containers stayed up"
    $services = @("db", "api", "worker", "web", "ngrok")
    foreach ($svc in $services) {
        $running = Invoke-Compose ps -q --status running $svc
        if (-not $running) {
            throw "FAIL: service $svc is not running"
        }
        Write-Host "ok: $svc running" -ForegroundColor Green
    }

    Write-Step "Turn pipeline: add udhaar and payment (mock rules)"
    $session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
    $loginBody = @{ email = "sharma@demo.voicekhata.test"; password = "demo1234" } | ConvertTo-Json
    $null = Invoke-RestMethod -Uri "$WebUrl/api/auth/login" -Method Post -Body $loginBody -ContentType "application/json" -WebSession $session

    function Invoke-Turn {
        param([string]$Text)
        $body = @{ text = $Text } | ConvertTo-Json
        return Invoke-RestMethod -Uri "$WebUrl/api/turn" -Method Post -Body $body -ContentType "application/json" -WebSession $session
    }

    $udhaar = Invoke-Turn "Verma ji ke 450 udhaar, kal denge"
    Assert-Contains ($udhaar | ConvertTo-Json) '"status":"ok"' "udhaar turn understood"
    Assert-Contains ($udhaar | ConvertTo-Json) '"type":"entry_saved"' "udhaar turn returns saved-entry card"
    Assert-Contains ($udhaar | ConvertTo-Json) '"amount_paise":45000' "udhaar amount is 45000 paise"

    $payment = Invoke-Turn "Verma ji ne 200 wapas diye"
    Assert-Contains ($payment | ConvertTo-Json) '"kind":"payment"' "payment turn saved as payment"
    Assert-Contains ($payment | ConvertTo-Json) '"amount_paise":20000' "payment amount is 20000 paise"

    Write-Step "Balance query (feature 07)"
    $before = Invoke-RestMethod -Uri "$WebUrl/api/entries?limit=1" -Method Get -WebSession $session
    $query = Invoke-Turn "Verma ji ka kitna baaki hai"
    Assert-Contains ($query | ConvertTo-Json) '"type":"balance"' "balance query returns balance card"

    $customerId = Get-FirstField ($query | ConvertTo-Json) "customer_id"
    if (-not $customerId) {
        throw "FAIL: balance card has no customer_id"
    }

    $cardBalance = Get-FirstField ($query | ConvertTo-Json) "balance_paise"
    $ledgerBalance = Invoke-RestMethod -Uri "$WebUrl/api/customers/$customerId/balance" -Method Get -WebSession $session
    $ledgerBalancePaise = Get-FirstField ($ledgerBalance | ConvertTo-Json) "balance_paise"

    if ($cardBalance -ne $ledgerBalancePaise) {
        throw "FAIL: balance card says '$cardBalance', ledger says '$ledgerBalancePaise'"
    }
    Write-Host "ok: balance card equals ledger balance ($cardBalance paise)" -ForegroundColor Green

    $after = Invoke-RestMethod -Uri "$WebUrl/api/entries?limit=1" -Method Get -WebSession $session
    if (($before | ConvertTo-Json) -ne ($after | ConvertTo-Json)) {
        throw "FAIL: query wrote an entry"
    }
    Write-Host "ok: query wrote nothing" -ForegroundColor Green

    Write-Step "WhatsApp in mock mode (feature 08)"
    $phone = Invoke-RestMethod -Uri "$WebUrl/api/phone/$customerId" -Method Get -WebSession $session
    Assert-Contains ($phone | ConvertTo-Json) '"kind":"confirmation"' "simulated phone shows confirmation"
    Assert-Contains ($phone | ConvertTo-Json) '"channel":"mock"' "went through mock channel"

    # Find the last confirmation's entry_id
    $phoneJson = $phone | ConvertTo-Json -Depth 10
    if ($phoneJson -match '"kind":"confirmation"[^}]*"entry_id":"([0-9a-f-]+)"') {
        $lastEntry = $matches[1]
    } else {
        throw "FAIL: no confirmation with entry_id in phone thread"
    }

    $answerBody = @{ body = "OK" } | ConvertTo-Json
    $answer = Invoke-RestMethod -Uri "$WebUrl/api/phone/$customerId/reply" -Method Post -Body $answerBody -ContentType "application/json" -WebSession $session
    Assert-Contains ($answer | ConvertTo-Json) '"label":"confirm"' "reply OK classified as confirm"

    $relatedEntry = Get-FirstField ($answer | ConvertTo-Json) "related_entry_id"
    if ($relatedEntry -ne $lastEntry) {
        throw "FAIL: OK went to entry '$relatedEntry', expected '$lastEntry'"
    }
    Write-Host "ok: OK applies to last confirmation's entry" -ForegroundColor Green

    $entry = Invoke-RestMethod -Uri "$WebUrl/api/entries/$relatedEntry" -Method Get -WebSession $session
    Assert-Contains ($entry | ConvertTo-Json) '"confirmation":"verified"' "entry is now verified"

    Write-Host "`nSMOKE PARTIAL: skeleton, login, add udhaar/payment, balance query and mock WhatsApp confirmation passed; reminders (09) not covered yet." -ForegroundColor Yellow

} catch {
    Write-Host "`nSMOKE FAILED: $_" -ForegroundColor Red
    Write-Host "`n--- Last api/web logs ---" -ForegroundColor Yellow
    Invoke-Compose logs --tail=50 api web
    exit 1
} finally {
    if (-not $env:KEEP_UP) {
        Write-Host "`nTearing down..." -ForegroundColor Cyan
        Invoke-Compose down -v --remove-orphans
    }
}
