#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
export GOPATH=/root/go

# Detect project path dynamically
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Convert Windows path to WSL path if needed
if [[ "$SCRIPT_DIR" == *"BlockRelief-Fabric"* ]]; then
    PROJECT_DIR="$SCRIPT_DIR"
else
    # Try common mount points
    if [ -d "/mnt/e/BlockRelief-Fabric - Copy" ]; then
        PROJECT_DIR="/mnt/e/BlockRelief-Fabric - Copy"
    elif [ -d "/mnt/e/BlockRelief-Fabric" ]; then
        PROJECT_DIR="/mnt/e/BlockRelief-Fabric"
    else
        echo "❌ Project directory not found. Please run this script from the project folder."
        exit 1
    fi
fi

echo "Project directory: $PROJECT_DIR"

echo "===== 1. COPY chaincode to WSL local ====="
rm -rf /root/chaincode-blockrelief
mkdir -p /root/chaincode-blockrelief
cp -r "$PROJECT_DIR/chaincode/blockrelief/"* /root/chaincode-blockrelief/
cd /root/chaincode-blockrelief
ls -la

echo "===== 2. Vendor dependencies ====="
go mod vendor 2>&1 | tail -5
echo "vendor exit: $?"

echo "===== 3. DEPLOY blockrelief chaincode ====="
cd /root/fabric-samples/test-network

# Check if network is running
if ! docker ps | grep -q "peer0.org1.example.com"; then
    echo "❌ Fabric network is not running. Starting network first..."
    ./network.sh up createChannel -c mychannel 2>&1 | tail -10
fi

./network.sh deployCC -ccn blockrelief -ccp /root/chaincode-blockrelief -ccl go 2>&1 | tail -20

echo "===== DONE ====="
