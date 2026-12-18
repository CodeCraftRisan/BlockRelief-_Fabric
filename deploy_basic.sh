#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
cd /root/fabric-samples/test-network

echo "===== DEPLOY BASIC SAMPLE CHAINCODE ====="
./network.sh deployCC -ccn basic -ccp ../asset-transfer-basic/chaincode-go -ccl go 2>&1 | tail -20

echo ""
echo "===== VERIFY: Query the basic chaincode ====="
docker exec peer0.org1.example.com peer chaincode query -C mychannel -n basic -c '{"Args":["GetAllAssets"]}' 2>&1 | head -5

echo "===== DONE ====="
