#!/bin/bash
export PATH=/usr/local/go/bin:/root/fabric-samples/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
export GOPATH=/root/go

# Detect project path dynamically
if [ -d "/root/fabric-samples/test-network" ]; then
    TEST_NETWORK="/root/fabric-samples/test-network"
else
    echo "❌ Fabric test-network not found at /root/fabric-samples/test-network"
    exit 1
fi

# Find project directory: prefer THIS script's own folder (works for any folder
# name — "BlockRelief-Fabric", "BlockRelief-Fabric - Copy", etc.), then fall
# back to the historical hardcoded paths.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR=""
if [ -d "$SCRIPT_DIR/chaincode/blockrelief" ]; then
    PROJECT_DIR="$SCRIPT_DIR"
elif [ -d "/mnt/e/BlockRelief-Fabric - Copy" ]; then
    PROJECT_DIR="/mnt/e/BlockRelief-Fabric - Copy"
elif [ -d "/mnt/e/BlockRelief-Fabric" ]; then
    PROJECT_DIR="/mnt/e/BlockRelief-Fabric"
else
    echo "❌ Project directory not found"
    exit 1
fi

echo "Project directory: $PROJECT_DIR"

echo "===== 1. Build test ====="
cd "$PROJECT_DIR/chaincode/blockrelief" 2>/dev/null || cd /root/chaincode-blockrelief
rm -f /tmp/blockrelief_test
go mod tidy 2>&1 | tail -3
go build -o /tmp/blockrelief_test . 2>&1
if [ -f /tmp/blockrelief_test ]; then
  echo "BUILD SUCCESS!"
else
  echo "BUILD FAILED"
  exit 1
fi

echo ""
echo "===== 2. Copy to WSL local ====="
rm -rf /root/chaincode-blockrelief
mkdir -p /root/chaincode-blockrelief
cp -r "$PROJECT_DIR/chaincode/blockrelief/"* /root/chaincode-blockrelief/
cd /root/chaincode-blockrelief
go mod vendor 2>&1 | tail -3
echo "Vendor done"

echo ""
echo "===== 3. Reset network + deploy ====="
cd "$TEST_NETWORK"
./network.sh down 2>&1 | tail -2
./network.sh up createChannel -c mychannel 2>&1 | grep -E "Channel '.*' created|error" | tail -2
# Explicit endorsement policy: BOTH organizations must endorse every transaction
# -cccg wires the private data collection (victimPrivateData) used by
# RegisterVictimPrivateData/GetVictimPrivateData (s10: PDC was declared in
# code but never deployed).
./network.sh deployCC -ccn blockrelief -ccp /root/chaincode-blockrelief -ccl go \
  -ccep "AND('Org1MSP.peer','Org2MSP.peer')" \
  -cccg /root/chaincode-blockrelief/collections.json 2>&1 | grep -E "Committed chaincode definition for chaincode 'blockrelief'" | tail -2

echo ""
echo "===== 4. Verify endorsement policy ====="
export FABRIC_CFG_PATH="$TEST_NETWORK/../config"
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH="$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp"
export CORE_PEER_TLS_ROOTCERT_FILE="$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
peer lifecycle chaincode querycommitted --channelID mychannel --name blockrelief \
  --cafile "$TEST_NETWORK/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem" 2>&1

echo "===== NETWORK READY ====="
