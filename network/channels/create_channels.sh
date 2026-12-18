#!/bin/bash
# ============================================================
# Multi-Channel Architecture Setup for BlockRelief
# ============================================================
# Creates 2 specialized channels:
#   1. donation-channel  → Donation transactions only
#   2. relief-channel    → Victim registration + distribution + payment
# ============================================================

set -e

echo "=== BlockRelief Multi-Channel Setup ==="
echo ""

# Environment setup
export FABRIC_CFG_PATH=/root/fabric-samples/config
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin

TEST_NETWORK=/root/fabric-samples/test-network
CHANNEL_NAME_DONATION="donation-channel"
CHANNEL_NAME_RELIEF="relief-channel"

cd $TEST_NETWORK

# ============================================================
# Step 1: Create donation-channel
# ============================================================
echo "[1/4] Creating donation-channel..."

# Ensure channels/ dir exists (configtxgen writes here)
mkdir -p $TEST_NETWORK/channels

# Generate channel artifact if not exists
if [ ! -f "$TEST_NETWORK/channels/$CHANNEL_NAME_DONATION.block" ]; then
    cd $TEST_NETWORK
    configtxgen -configPath $FABRIC_CFG_PATH -profile TwoOrgsChannel -outputCreateChannelTx ./channels/${CHANNEL_NAME_DONATION}.tx -channelID $CHANNEL_NAME_DONATION 2>&1
    rc=$?
    if [ $rc -ne 0 ]; then
        echo "  WARN: configtxgen failed (TwoOrgsChannel profile missing?) — skipping multi-channel creation"
        echo "  Channels will fall back to mychannel at runtime via fabric_stats.py"
        exit 0
    fi

    # Create channel
    peer channel create -o localhost:7050 -c $CHANNEL_NAME_DONATION -f ./channels/${CHANNEL_NAME_DONATION}.tx --outputBlock ./channels/${CHANNEL_NAME_DONATION}.block --tls --cafile $TEST_NETWORK/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem 2>&1

    echo "  OK donation-channel created"
else
    echo "  SKIP donation-channel already exists"
fi

# ============================================================
# Step 2: Create relief-channel
# ============================================================
echo "[2/4] Creating relief-channel..."

if [ ! -f "$TEST_NETWORK/channels/$CHANNEL_NAME_RELIEF.block" ]; then
    configtxgen -configPath $FABRIC_CFG_PATH -profile TwoOrgsChannel -outputCreateChannelTx ./channels/${CHANNEL_NAME_RELIEF}.tx -channelID $CHANNEL_NAME_RELIEF
    
    peer channel create -o localhost:7050 -c $CHANNEL_NAME_RELIEF -f ./channels/${CHANNEL_NAME_RELIEF}.tx --outputBlock ./channels/${CHANNEL_NAME_RELIEF}.block --tls --cafile $TEST_NETWORK/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem
    
    echo "✅ relief-channel created"
else
    echo "⚠️  relief-channel already exists, skipping creation"
fi

# ============================================================
# Step 3: Join peers to donation-channel
# ============================================================
echo "[3/4] Joining peers to donation-channel..."

# Org1 peer
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_TLS_ROOTCERT_FILE=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt

peer channel join -b ./channels/${CHANNEL_NAME_DONATION}.block

# Org2 peer
export CORE_PEER_LOCALMSPID=Org2MSP
export CORE_PEER_ADDRESS=localhost:9051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt

peer channel join -b ./channels/${CHANNEL_NAME_DONATION}.block

echo "✅ Peers joined donation-channel"

# ============================================================
# Step 4: Join peers to relief-channel
# ============================================================
echo "[4/4] Joining peers to relief-channel..."

# Org1 peer
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$TEST_NETWORK/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt

peer channel join -b ./channels/${CHANNEL_NAME_RELIEF}.block

# Org2 peer
export CORE_PEER_LOCALMSPID=Org2MSP
export CORE_PEER_ADDRESS=localhost:9051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=$TEST_NETWORK/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt

peer channel join -b ./channels/${CHANNEL_NAME_RELIEF}.block

echo "✅ Peers joined relief-channel"

echo ""
echo "=== Multi-Channel Setup Complete ==="
echo "Channels:"
echo "  - donation-channel  (donation transactions)"
echo "  - relief-channel    (victim registration + distribution + payment)"
echo ""
echo "Next: Deploy chaincode to each channel"
echo "  ./deploy_chaincode.sh"
