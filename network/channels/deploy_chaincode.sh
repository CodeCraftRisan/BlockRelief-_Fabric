#!/bin/bash
# ============================================================
# Deploy chaincode to multiple channels
# ============================================================

set -e

export FABRIC_CFG_PATH=/root/fabric-samples/config
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin

TEST_NETWORK=/root/fabric-samples/test-network
CHAINCODE_NAME="blockrelief"
CHAINCODE_VERSION="v2"
CHAINCODE_PATH="$TEST_NETWORK/../chaincode/blockrelief"
CC_SEQUENCE=2

cd $TEST_NETWORK

ORG1_CA=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt
ORG2_CA=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt
ORDERER_CA=$TEST_NETWORK/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem

# ============================================================
# Deploy to donation-channel
# ============================================================
echo "[1/2] Deploying chaincode to donation-channel..."

export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG1_CA

peer lifecycle chaincode package ${CHAINCODE_NAME}.tar.gz \
  --path $CHAINCODE_PATH \
  --lang golang \
  --label ${CHAINCODE_NAME}_${CHAINCODE_VERSION}

peer lifecycle chaincode install ${CHAINCODE_NAME}.tar.gz

export CORE_PEER_LOCALMSPID=Org2MSP
export CORE_PEER_ADDRESS=localhost:9051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG2_CA

peer lifecycle chaincode install ${CHAINCODE_NAME}.tar.gz

# Query installed chaincode
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG1_CA

PACKAGE_ID=$(peer lifecycle chaincode queryinstalled | grep ${CHAINCODE_NAME}_${CHAINCODE_VERSION} | sed -e 's/^Package ID: //' -e 's/, Label:.*$//')

echo "Package ID: $PACKAGE_ID"

# Approve for Org1
peer lifecycle chaincode approveformyorg -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --channelID donation-channel \
  --name $CHAINCODE_NAME --version $CHAINCODE_VERSION \
  --package-id $PACKAGE_ID \
  --sequence $CC_SEQUENCE \
  --tls --cafile $ORDERER_CA

# Approve for Org2
export CORE_PEER_LOCALMSPID=Org2MSP
export CORE_PEER_ADDRESS=localhost:9051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG2_CA

peer lifecycle chaincode approveformyorg -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --channelID donation-channel \
  --name $CHAINCODE_NAME --version $CHAINCODE_VERSION \
  --package-id $PACKAGE_ID \
  --sequence $CC_SEQUENCE \
  --tls --cafile $ORDERER_CA

# Commit to donation-channel
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG1_CA

peer lifecycle chaincode commit -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --channelID donation-channel \
  --name $CHAINCODE_NAME --version $CHAINCODE_VERSION \
  --sequence $CC_SEQUENCE \
  --tls --cafile $ORDERER_CA \
  --peerAddresses localhost:7051 --tlsRootCertFiles $ORG1_CA \
  --peerAddresses localhost:9051 --tlsRootCertFiles $ORG2_CA

echo "✅ Chaincode deployed to donation-channel"

# ============================================================
# Deploy to relief-channel
# ============================================================
echo "[2/2] Deploying chaincode to relief-channel..."

export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG1_CA

# Approve for Org1
peer lifecycle chaincode approveformyorg -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --channelID relief-channel \
  --name $CHAINCODE_NAME --version $CHAINCODE_VERSION \
  --package-id $PACKAGE_ID \
  --sequence $CC_SEQUENCE \
  --tls --cafile $ORDERER_CA

# Approve for Org2
export CORE_PEER_LOCALMSPID=Org2MSP
export CORE_PEER_ADDRESS=localhost:9051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG2_CA

peer lifecycle chaincode approveformyorg -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --channelID relief-channel \
  --name $CHAINCODE_NAME --version $CHAINCODE_VERSION \
  --package-id $PACKAGE_ID \
  --sequence $CC_SEQUENCE \
  --tls --cafile $ORDERER_CA

# Commit to relief-channel
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$ORG1_CA

peer lifecycle chaincode commit -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  --channelID relief-channel \
  --name $CHAINCODE_NAME --version $CHAINCODE_VERSION \
  --sequence $CC_SEQUENCE \
  --tls --cafile $ORDERER_CA \
  --peerAddresses localhost:7051 --tlsRootCertFiles $ORG1_CA \
  --peerAddresses localhost:9051 --tlsRootCertFiles $ORG2_CA

echo "✅ Chaincode deployed to relief-channel"

echo ""
echo "=== Multi-Channel Deployment Complete ==="
echo "Channels:"
echo "  - donation-channel: blockrelief v2"
echo "  - relief-channel:   blockrelief v2"
echo ""
echo "Query examples:"
echo "  peer chaincode query -C donation-channel -n blockrelief -c '{\"Args\":[\"GetAllDonations\"]}'"
echo "  peer chaincode query -C relief-channel -n blockrelief -c '{\"Args\":[\"GetAllVictims\"]}'"
