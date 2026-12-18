#!/bin/bash
# Initialize all 5 regions on Fabric blockchain
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

CA_ORDERER="$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"
CA_ORG1="$PWD/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
CA_ORG2="$PWD/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"

echo "===== Initializing Regions ====="

# SYLHET
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["InitializeRegion","SYLHET","Sylhet","300000"]}' 2>&1 | grep -E "Chaincode invoke successful|status:200|already exists"
sleep 3

# KURIGRAM
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["InitializeRegion","KURIGRAM","Kurigram","250000"]}' 2>&1 | grep -E "Chaincode invoke successful|status:200|already exists"
sleep 3

# SUNAMGANJ
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["InitializeRegion","SUNAMGANJ","Sunamganj","200000"]}' 2>&1 | grep -E "Chaincode invoke successful|status:200|already exists"
sleep 3

# NETROKONA
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["InitializeRegion","NETROKONA","Netrokona","150000"]}' 2>&1 | grep -E "Chaincode invoke successful|status:200|already exists"
sleep 3

# FENI
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["InitializeRegion","FENI","Feni","100000"]}' 2>&1 | grep -E "Chaincode invoke successful|status:200|already exists"

echo "===== Regions Initialized ====="
