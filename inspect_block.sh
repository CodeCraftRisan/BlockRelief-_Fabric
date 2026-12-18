#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

echo "===== Inspect last committed block (block 14, 0-indexed) ====="
# Get the latest block number
HEIGHT=$(peer channel getinfo -c mychannel 2>&1 | grep -oE '"height":[0-9]+' | cut -d: -f2)
echo "Current height: $HEIGHT"
LAST=$((HEIGHT - 1))
echo "Inspecting block: $LAST"

peer channel fetch $LAST ./channel-artifacts/lastblock.pb -o localhost:7050 \
  --ordererTLSHostnameOverride orderer.example.com -c mychannel \
  --tls --cafile "$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem" 2>&1 | tail -3

# Decode the block
configtxlator proto_decode --input ./channel-artifacts/lastblock.pb --type common.Block --output ./channel-artifacts/lastblock.json 2>&1

# Show the read/write sets
jq '.data.data[0].payload.data.actions[0].payload.action.endorsed_actions[0] | {proposal_response_payload, endorsements}' ./channel-artifacts/lastblock.json 2>&1 | head -60

echo ""
echo "===== Endorsement response (the write set is in here, base64) ====="
jq -r '.data.data[0].payload.data.actions[0].payload.action.endorsed_actions[0].proposal_response_payload' ./channel-artifacts/lastblock.json 2>&1 | base64 -d 2>/dev/null | base64 -d 2>/dev/null | head -c 2000

echo ""
echo "===== DONE ====="
