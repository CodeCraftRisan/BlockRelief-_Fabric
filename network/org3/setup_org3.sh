#!/bin/bash
# ============================================================
# Add Org3 (Bank) to BlockRelief Fabric Network
# ============================================================
# This script generates crypto material for Org3 and
# creates a peer that can join existing channels.
# ============================================================

set -e

echo "=== Adding Org3 (Bank) to BlockRelief Network ==="
echo ""

export FABRIC_CFG_PATH=/root/fabric-samples/config
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin

TEST_NETWORK=/root/fabric-samples/test-network
ORG3_NAME="org3.example.com"
ORG3_MSP="Org3MSP"

cd $TEST_NETWORK

# ============================================================
# Step 1: Generate Org3 crypto material
# ============================================================
echo "[1/4] Generating Org3 crypto material..."

if [ ! -d "$TEST_NETWORK/organizations/peerOrganizations/$ORG3_NAME" ]; then
    cryptogen generate \
      --config=./organizations/cryptogen/crypto-config-org3.yaml \
      --output="organizations"
    
    echo "✅ Org3 crypto material generated"
else
    echo "⚠️  Org3 crypto material already exists"
fi

# ============================================================
# Step 2: Create Org3 peer
# ============================================================
echo "[2/4] Creating Org3 peer docker container..."

# Check if peer container already exists
if [ "$(docker ps -aq -f name=peer0.org3)" ]; then
    echo "⚠️  peer0.org3 container already exists"
else
    # Create peer container (peer image should already be pulled)
    docker run -d \
      --name peer0.org3.example.com \
      --network fabric_test \
      -e FABRIC_CFG_PATH=/etc/hyperledger/fabric \
      -e CORE_PEER_ID=peer0.org3.example.com \
      -e CORE_PEER_ADDRESS=peer0.org3.example.com:11051 \
      -e CORE_PEER_LISTENADDRESS=0.0.0.0:11051 \
      -e CORE_PEER_CHAINCODEADDRESS=peer0.org3.example.com:11052 \
      -e CORE_PEER_CHAINCODELISTENADDRESS=0.0.0.0:11052 \
      -e CORE_PEER_GOSSIP_BOOTSTRAP=peer0.org3.example.com:11051 \
      -e CORE_PEER_GOSSIP_EXTERNALENDPOINT=peer0.org3.example.com:11051 \
      -e CORE_PEER_LOCALMSPID=$ORG3_MSP \
      -e CORE_PEER_MSPCONFIGPATH=/etc/hyperledger/fabric/msp \
      -e CORE_PEER_TLS_ENABLED=true \
      -e CORE_PEER_TLS_CERT_FILE=/etc/hyperledger/fabric/tls/server.crt \
      -e CORE_PEER_TLS_KEY_FILE=/etc/hyperledger/fabric/tls/server.key \
      -e CORE_PEER_TLS_ROOTCERT_FILE=/etc/hyperledger/fabric/tls/ca.crt \
      -e CORE_LEDGER_STATE_STATEDATABASE=CouchDB \
      -e CORE_LEDGER_STATE_COUCHDBCONFIG_COUCHDBADDRESS=couchdb3:5984 \
      -e CORE_LEDGER_STATE_COUCHDBCONFIG_USERNAME= \
      -e CORE_LEDGER_STATE_COUCHDBCONFIG_PASSWORD= \
      -p 11051:11051 \
      -v $TEST_NETWORK/organizations/peerOrganizations/$ORG3_NAME/peers/peer0.$ORG3_NAME:/etc/hyperledger/fabric \
      hyperledger/fabric-peer:2.5.16 \
      peer node start
    
    echo "✅ peer0.org3 container created"
fi

# ============================================================
# Step 3: Join Org3 peer to mychannel
# ============================================================
echo "[3/4] Joining Org3 peer to mychannel..."

export CORE_PEER_LOCALMSPID=$ORG3_MSP
export CORE_PEER_ADDRESS=localhost:11051
export CORE_PEER_MSPCONFIGPATH=$TEST_NETWORK/organizations/peerOrganizations/$ORG3_NAME/users/Admin@$ORG3_NAME/msp
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_TLS_ROOTCERT_FILE=$TEST_NETWORK/organizations/peerOrganizations/$ORG3_NAME/peers/peer0.$ORG3_NAME/tls/ca.crt

# Fetch channel block from orderer
peer channel fetch 0 mychannel.block -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com -c mychannel --tls --cafile $TEST_NETWORK/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem

# Join channel
peer channel join -b mychannel.block

echo "✅ Org3 peer joined mychannel"

# ============================================================
# Step 4: Update connection profile
# ============================================================
echo "[4/4] Updating connection profile..."

cat > /root/fabric-samples/network/connection-profile.json << 'EOF'
{
  "name": "test-network-blockrelief",
  "version": "1.0.0",
  "client": {
    "organization": "Org1",
    "connection": {
      "timeout": {
        "peer": {
          "endorser": "300"
        }
      }
    }
  },
  "organizations": {
    "Org1": {
      "mspid": "Org1MSP",
      "peers": ["peer0.org1.example.com"],
      "certificateAuthorities": ["ca.org1.example.com"]
    },
    "Org2": {
      "mspid": "Org2MSP",
      "peers": ["peer0.org2.example.com"],
      "certificateAuthorities": ["ca.org2.example.com"]
    },
    "Org3": {
      "mspid": "Org3MSP",
      "peers": ["peer0.org3.example.com"],
      "certificateAuthorities": ["ca.org3.example.com"]
    }
  },
  "peers": {
    "peer0.org1.example.com": {
      "url": "grpc://localhost:7051"
    },
    "peer0.org2.example.com": {
      "url": "grpc://localhost:9051"
    },
    "peer0.org3.example.com": {
      "url": "grpc://localhost:11051"
    }
  },
  "certificateAuthorities": {
    "ca.org1.example.com": {
      "url": "http://localhost:7054",
      "caName": "ca-org1"
    },
    "ca.org2.example.com": {
      "url": "http://localhost:8054",
      "caName": "ca-org2"
    },
    "ca.org3.example.com": {
      "url": "http://localhost:13054",
      "caName": "ca-org3"
    }
  }
}
EOF

echo "✅ Connection profile updated with Org3"

echo ""
echo "=== Org3 Setup Complete ==="
echo "Peer: peer0.org3.example.com (port 11051)"
echo "MSP: $ORG3_MSP"
echo ""
echo "Verify:"
echo "  docker ps | grep peer0.org3"
echo "  peer channel list -o localhost:7050 --tls --cafile $TEST_NETWORK/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem"
