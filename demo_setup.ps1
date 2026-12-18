# ============================================================
#  BlockRelief-Fabric : Demo Setup Script
# ============================================================
#  Supervisor-এর সামনে দেখানোর আগে এই script চালাও।
#  এটা একটা "perfect demo state" তৈরি করে:
#    - Fabric network চালু + chaincode deployed
#    - 420 জন victim registered
#    - 800,000 BDT donated (80%)  ← দাতা portal দিয়ে বাকিটা দেখানো হবে
#    - DISTRIBUTE হয়নি (যাতে live distribute দেখাতে পারো)
#
#  Run: powershell -ExecutionPolicy Bypass -File demo_setup.ps1
# ============================================================

$ErrorActionPreference = "Continue"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  BLOCKRELIEF : FABRIC DEMO SETUP" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# ---- Step 0: Ensure Docker is running ----
Write-Host "`n[0/4] Checking Docker..." -ForegroundColor Yellow
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
docker info 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker not running. Starting Docker Desktop..." -ForegroundColor Yellow
    Start-Process -FilePath "C:\Users\jhhjh\AppData\Local\Programs\DockerDesktop\Docker Desktop.exe"
    $t = 0
    while ($t -lt 12) {
        Start-Sleep -Seconds 10
        docker info 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        $t++
    }
}
if ($LASTEXITCODE -ne 0) { Write-Host "Docker could not be started!" -ForegroundColor Red; exit 1 }
Write-Host "Docker is running." -ForegroundColor Green

# ---- Step 1: Network + chaincode ----
Write-Host "`n[1/5] Network reset + chaincode deploy..." -ForegroundColor Yellow
$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$WSL_DIR = "/mnt/e/" + (Split-Path -Leaf $SCRIPT_DIR).Replace(" ", "\ ")
$PY = Join-Path $SCRIPT_DIR ".venv\Scripts\python.exe"
if (-not (Test-Path $PY)) { $PY = "python" }
wsl -d Ubuntu -- bash -c "$WSL_DIR/rebuild_deploy.sh"
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED" -ForegroundColor Red; exit 1 }

# ---- Step 1b: Initialize 5 regions (required before registration) ----
Write-Host "`n[1b/5] Initializing 5 regions..." -ForegroundColor Yellow
wsl -d Ubuntu -- bash -c "$WSL_DIR/init_regions.sh"
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED at region init" -ForegroundColor Red; exit 1 }

# ---- Step 2: Register 420 ----
Write-Host "`n[2/5] Registering 420 victims..." -ForegroundColor Yellow
Set-Location $SCRIPT_DIR
& $PY backend/register_all.py
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED" -ForegroundColor Red; exit 1 }

# ---- Step 3: Donate 800,000 (80%) via chaincode ----
Write-Host "`n[3/5] Donating 800,000 BDT (80% of target)..." -ForegroundColor Yellow
& $PY -c "
import sys
sys.path.insert(0, r'$SCRIPT_DIR\backend')
import fabric_stats
ok, detail = fabric_stats.invoke('Donate', '800000.00')
print('Donate 800000:', ok, detail)
print('Stats:', fabric_stats.get_stats())
"

# ---- Step 4: Start API server ----
Write-Host "`n[4/5] Starting Fabric API..." -ForegroundColor Yellow
Get-Process -Name python -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Start-Process -FilePath $PY -ArgumentList "backend/fabric_api_v2.py" -WorkingDirectory $SCRIPT_DIR -WindowStyle Hidden
Start-Sleep -Seconds 4

Write-Host "`n============================================================" -ForegroundColor Green
Write-Host "  DEMO READY!" -ForegroundColor Green
Write-Host "  - 420 victims registered" -ForegroundColor Green
Write-Host "  - 800,000 / 1,000,000 BDT donated (80%)" -ForegroundColor Green
Write-Host "  - NOT distributed (live demo-তে distribute দেখাবে)" -ForegroundColor Green
Write-Host "  - API + Dashboard: http://127.0.0.1:5001" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
