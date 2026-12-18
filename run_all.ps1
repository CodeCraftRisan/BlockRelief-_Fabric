# ============================================================
#  BlockRelief-Fabric : Run Full Pipeline (Windows)
# ============================================================
#  এই script পুরো Hyperledger Fabric pipeline চালায়:
#    1. Test network reset + blockrelief chaincode deploy
#    2. 420 জন victim register
#    3. Donate + FinalizeDistribution (on-chain)
#    4. Off-chain distribution (bank + receipt + SMS)
#    5. Flask API চালু (dashboard-এর জন্য)
#
#  Require: Docker Desktop চালু + WSL Ubuntu ready
# ============================================================

$ErrorActionPreference = "Continue"
$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$PY = Join-Path $SCRIPT_DIR ".venv\Scripts\python.exe"
if (-not (Test-Path $PY)) { $PY = "python" }
$WSL_DISTRO = if ($env:BLOCKRELIEF_WSL_DISTRO) { $env:BLOCKRELIEF_WSL_DISTRO } else { "Ubuntu-22.04" }
$WSL_PATH = (wsl -d $WSL_DISTRO -- wslpath -a $SCRIPT_DIR).Trim()
if (-not $WSL_PATH.StartsWith("/")) { Write-Host "Could not resolve project path in WSL" -ForegroundColor Red; exit 1 }

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  BLOCKRELIEF : HYPERLEDGER FABRIC FULL PIPELINE" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# ---- Step 1: Reset network + deploy chaincode ----
Write-Host "`n[1/5] Resetting Fabric network + deploying chaincode..." -ForegroundColor Yellow
wsl -d $WSL_DISTRO -- bash "$WSL_PATH/rebuild_deploy.sh"
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED at step 1" -ForegroundColor Red; exit 1 }

# ---- Step 2: Initialize 5 regions (required before victim registration) ----
Write-Host "`n[2/6] Initializing 5 regions on-chain..." -ForegroundColor Yellow
wsl -d $WSL_DISTRO -- bash "$WSL_PATH/init_regions.sh"
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED at step 2" -ForegroundColor Red; exit 1 }

# ---- Step 3: Register all 420 victims ----
Write-Host "`n[3/6] Registering 420 victims on Fabric..." -ForegroundColor Yellow
Set-Location $SCRIPT_DIR
& $PY backend/register_all.py
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED at step 3" -ForegroundColor Red; exit 1 }

# ---- Step 4: Donate + FinalizeDistribution ----
Write-Host "`n[4/6] Donating + Finalizing distribution on-chain..." -ForegroundColor Yellow
wsl -d $WSL_DISTRO -- bash "$WSL_PATH/test_lifecycle.sh"
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED at step 4" -ForegroundColor Red; exit 1 }

# ---- Step 5: Off-chain distribution ----
Write-Host "`n[5/6] Off-chain distribution (bank + receipt + SMS)..." -ForegroundColor Yellow
& $PY backend/fabric_distribute.py --no-multisig
if ($LASTEXITCODE -ne 0) { Write-Host "FAILED at step 5" -ForegroundColor Red; exit 1 }

# ---- Step 6: Start Flask API (v2 serves frontend on same port) ----
Write-Host "`n[6/6] Starting Fabric API server on http://127.0.0.1:5001 ..." -ForegroundColor Yellow
Get-Process -Name python -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
Start-Process -FilePath $PY -ArgumentList "backend/fabric_api_v2.py" -WorkingDirectory $SCRIPT_DIR -WindowStyle Hidden

Write-Host "`n============================================================" -ForegroundColor Green
Write-Host "  PIPELINE COMPLETE!" -ForegroundColor Green
Write-Host "  Dashboard: http://127.0.0.1:5001/" -ForegroundColor Green
Write-Host "  API      : http://127.0.0.1:5001/api/summary" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
