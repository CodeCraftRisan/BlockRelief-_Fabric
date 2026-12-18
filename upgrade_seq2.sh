#!/bin/bash
# One-shot chaincode UPGRADE: sequence 2, version 2.0
# Adds: proposal amount must equal victim allocation (s10 follow-up).
# Same endorsement policy + collections.json as sequence 1.
export PATH=/usr/local/go/bin:/root/fabric-samples/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
TEST="/root/fabric-samples/test-network"
cd "$TEST" || exit 1
export FABRIC_CFG_PATH="$TEST/../config"

CA_ORDERER="$TEST/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"
CA1="$TEST/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
CA2="$TEST/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
MSP1="$TEST/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp"
MSP2="$TEST/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp"

echo "===== 1. Package v2.0 ====="
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH="$MSP1"
export CORE_PEER_TLS_ROOTCERT_FILE="$CA1"
rm -f /tmp/blockrelief_2.0.tar.gz
peer lifecycle chaincode package /tmp/blockrelief_2.0.tar.gz \
  --path /root/chaincode-blockrelief --lang golang --label blockrelief_2.0
PKG_ID=$(peer lifecycle chaincode calculatepackageid /tmp/blockrelief_2.0.tar.gz)
echo "PKG_ID=$PKG_ID"

echo "===== 2. Install (Org1) ====="
peer lifecycle chaincode install /tmp/blockrelief_2.0.tar.gz 2>&1 | tail -1

echo "===== 3. Install (Org2) ====="
export CORE_PEER_LOCALMSPID=Org2MSP
export CORE_PEER_ADDRESS=localhost:9051
export CORE_PEER_MSPCONFIGPATH="$MSP2"
export CORE_PEER_TLS_ROOTCERT_FILE="$CA2"
peer lifecycle chaincode install /tmp/blockrelief_2.0.tar.gz 2>&1 | tail -1

APPROVE_ARGS=(approveformyorg -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com
  --tls --cafile "$CA_ORDERER" --channelID mychannel --name blockrelief
  --version 2.0 --package-id "$PKG_ID" --sequence 2
  --signature-policy "AND('Org1MSP.peer','Org2MSP.peer')"
  --collections-config /root/chaincode-blockrelief/collections.json)

echo "===== 4. Approve (Org1) ====="
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH="$MSP1"
export CORE_PEER_TLS_ROOTCERT_FILE="$CA1"
peer lifecycle chaincode "${APPROVE_ARGS[@]}" 2>&1 | tail -1

echo "===== 5. Approve (Org2) ====="
export CORE_PEER_LOCALMSPID=Org2MSP
export CORE_PEER_ADDRESS=localhost:9051
export CORE_PEER_MSPCONFIGPATH="$MSP2"
export CORE_PEER_TLS_ROOTCERT_FILE="$CA2"
peer lifecycle chaincode "${APPROVE_ARGS[@]}" 2>&1 | tail -1

echo "===== 6. Commit ====="
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH="$MSP1"
export CORE_PEER_TLS_ROOTCERT_FILE="$CA1"
peer lifecycle chaincode commit -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --tls --cafile "$CA_ORDERER" --channelID mychannel --name blockrelief \
  --version 2.0 --sequence 2 \
  --signature-policy "AND('Org1MSP.peer','Org2MSP.peer')" \
  --collections-config /root/chaincode-blockrelief/collections.json \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA2" 2>&1 | tail -1

echo "===== 7. Committed state ====="
peer lifecycle chaincode querycommitted --channelID mychannel --name blockrelief --cafile "$CA_ORDERER"
echo "===== UPGRADE DONE ====="
