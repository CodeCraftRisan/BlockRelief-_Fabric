#!/bin/bash
# BlockRelief - Register ONE victim via Fabric (2-org endorsement)
# Usage: register_one.sh <victimID> <regionID> <identityHash> <name> <score> <amountBDT> <fraudStatus>
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh 2>/dev/null
setGlobals 1

CA_ORG1="$PWD/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
CA_ORG2="$PWD/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
CA_ORDERER="$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"

peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c "{\"Args\":[\"RegisterVictim\",\"$1\",\"$2\",\"$3\",\"$4\",\"$5\",\"$6\",\"$7\"]}" 2>&1
