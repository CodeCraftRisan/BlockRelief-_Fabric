#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

echo "========== FINAL STATE ON BLOCKCHAIN =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "========== SAMPLE: GetVictim 1 =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetVictim","1"]}'

echo ""
echo "========== SAMPLE: GetVictim 420 =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetVictim","420"]}'

echo ""
echo "========== GetFundProgress =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetFundProgress"]}'

echo ""
echo "========== Ledger height =========="
peer channel getinfo -c mychannel 2>&1 | grep -oE '"height":[0-9]+'

echo "===== DONE ====="
