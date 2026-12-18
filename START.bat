@echo off
chcp 65001 >nul
echo ============================================
echo   BlockRelief-Fabric Quick Start
echo ============================================
echo.

REM Check if Docker is running
docker ps >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker Desktop is not running!
    echo Please start Docker Desktop and try again.
    pause
    exit /b 1
)

echo [1/5] Starting Fabric Network...
wsl -d Ubuntu -- bash "/mnt/e/BlockRelief-Fabric - Copy/deploy_blockrelief.sh"
if errorlevel 1 (
    echo [ERROR] Network deployment failed!
    pause
    exit /b 1
)

echo.
echo [2/5] Initializing 5 regions...
wsl -d Ubuntu -- bash "/mnt/e/BlockRelief-Fabric - Copy/init_regions.sh"
if errorlevel 1 (
    echo [ERROR] Region initialization failed!
    pause
    exit /b 1
)

echo.
echo [3/5] Registering 420 beneficiaries...
cd /d E:\BlockRelief-Fabric - Copy\backend
python register_all.py
if errorlevel 1 (
    echo [ERROR] Registration failed!
    pause
    exit /b 1
)

echo.
echo [4/5] Starting API Server...
start "BlockRelief API" cmd /k "cd /d E:\BlockRelief-Fabric - Copy\backend && python fabric_api_v2.py"

timeout /t 3 /nobreak >nul

echo.
echo [5/5] Opening Frontend...
start "" "E:\BlockRelief-Fabric - Copy\frontend\index_fabric.html"

echo.
echo ============================================
echo   Project is running!
echo ============================================
echo API: http://127.0.0.1:5001
echo Frontend: index_fabric.html
echo.
echo Press any key to exit...
pause >nul
