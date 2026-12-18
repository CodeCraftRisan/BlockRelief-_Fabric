#!/bin/bash
set -e
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export FABRIC_CFG_PATH=/root/fabric-samples/config
cd /root/fabric-samples/test-network

rm -rf /root/chaincode-blockrelief
mkdir -p /root/chaincode-blockrelief
cp -r '/mnt/e/BlockRelief-Fabric - Copy/chaincode/blockrelief/'* /root/chaincode-blockrelief/
cd /root/chaincode-blockrelief
go build -o blockrelief

cd /root/fabric-samples/test-network
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=/root/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_TLS_ROOTCERT_FILE=/root/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt

echo "=== Installing chaincode ==="
peer chaincode install -n blockrelief -v 1.0 -p /root/chaincode-blockrelief -l go 2>&1 | tail -10

echo "=== Instantiating ==="
peer chaincode instantiate -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com -C mychannel -n blockrelief -v 1.0 -c '{"Args":["Init"]}' -P 'AND("Org1MSP.peer","Org2MSP.peer")' 2>&1 | tail -15
