#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

echo "===== 1. Chaincode docker containers ====="
docker ps -a --format "{{.Names}} | {{.Image}} | {{.Status}}" | grep -iE "dev-|chaincode"

echo ""
echo "===== 2. Channel height on both peers ====="
cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh

echo "--- peer0.org1 ---"
setGlobals 1
peer channel getinfo -c mychannel 2>&1 | grep -oE '"height":[0-9]+'
echo "--- peer0.org2 ---"
setGlobals 2
peer channel getinfo -c mychannel 2>&1 | grep -oE '"height":[0-9]+'

echo ""
echo "===== 3. Query from Org2 (different peer) ====="
setGlobals 2
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetVictim","1"]}' 2>&1

echo ""
echo "===== 4. Query installed chaincodes ====="
setGlobals 1
peer lifecycle chaincode queryinstalled --output json 2>&1 | head -20

echo "===== DONE ====="
