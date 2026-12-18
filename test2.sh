#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

echo "===== HEIGHT BEFORE ====="
peer channel getinfo -c mychannel 2>&1 | grep -oE '"height":[0-9]+'

echo ""
echo "===== INVOKE RegisterVictim ====="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem" \
  -c '{"Args":["RegisterVictim","99","SYLHET","abc123def456","Test Person","50.00","1000.00","VALID"]}' \
  2>&1 | grep -oE '(txid=.*|status:[0-9]+|committed.*)'

echo ""
echo "===== WAIT 8s ====="
sleep 8

echo "===== HEIGHT AFTER ====="
peer channel getinfo -c mychannel 2>&1 | grep -oE '"height":[0-9]+'

echo ""
echo "===== QUERY GetVictim 99 ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetVictim","99"]}' 2>&1

echo ""
echo "===== QUERY identity:abc123def456 ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetVictim","99"]}' 2>&1

echo "===== DONE ====="
