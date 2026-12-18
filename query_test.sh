#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh

echo "===== Query victim 99 via peer0.org1 (explicit) ====="
peer chaincode query -C mychannel -n blockrelief \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$PWD/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt" \
  -c '{"Args":["GetVictim","99"]}' 2>&1

echo ""
echo "===== Query victim 99 via peer0.org2 (explicit) ====="
peer chaincode query -C mychannel -n blockrelief \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$PWD/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt" \
  -c '{"Args":["GetVictim","99"]}' 2>&1

echo ""
echo "===== Query GetContractStats via Org1 ====="
setGlobals 1
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}' 2>&1

echo ""
echo "===== Query GetFundProgress via Org1 ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetFundProgress"]}' 2>&1

echo "===== DONE ====="
