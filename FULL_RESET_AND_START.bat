@echo off
chcp 65001 >nul
echo ============================================
echo   BlockRelief-Fabric: FULL RESET + START
echo ============================================
echo.
echo This will:
echo   1. Stop and remove ALL Docker containers
echo   2. Start fresh Fabric network
echo   3. Deploy chaincode
echo   4. Initialize regions
echo   5. Register 420 beneficiaries
echo   6. Start API server
echo   7. Open frontend
echo.
pause

echo.
echo [1/7] Stopping existing Docker containers...
docker stop $(docker ps -aq) 2>nul
docker rm $(docker ps -aq) 2>nul
echo Done.
echo.

echo [2/7] Starting Fabric network...
wsl -d Ubuntu -- bash "/mnt/e/BlockRelief-Fabric - Copy/deploy_blockrelief.sh"
if errorlevel 1 (
    echo [ERROR] Network deployment failed!
    pause
    exit /b 1
)
echo.

echo [3/7] Waiting for network to stabilize...
timeout /t 10 /nobreak >nul
echo Done.
echo.

echo [4/7] Initializing regions...
wsl -d Ubuntu -- bash "/mnt/e/BlockRelief-Fabric - Copy/init_regions.sh"
echo.

echo [5/7] Registering 420 beneficiaries...
cd /d "E:\BlockRelief-Fabric - Copy\backend"
python register_all.py
if errorlevel 1 (
    echo [ERROR] Registration failed!
    pause
    exit /b 1
)
echo.

echo [6/7] Starting API server...
start "BlockRelief API" cmd /k "cd /d E:\BlockRelief-Fabric - Copy\backend && python fabric_api_v2.py"

timeout /t 5 /nobreak >nul
echo.

echo [7/7] Opening frontend...
start "" "E:\BlockRelief-Fabric - Copy\frontend\index_fabric.html"

echo.
echo ============================================
echo   BlockRelief-Fabric is now running!
echo ============================================
echo.
echo Services:
echo   - Fabric Network: Docker containers
echo   - API Server:     http://127.0.0.1:5001
echo   - Frontend:       index_fabric.html
echo.
echo Login credentials:
echo   - Admin: admin / blockrelief2026
echo.
echo Press any key to exit...
pause >nul
