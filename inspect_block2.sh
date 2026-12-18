#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root
cd /root/fabric-samples/test-network

echo "===== Full block JSON structure ====="
jq '.data.data[0].payload.data.actions[0]' ./channel-artifacts/lastblock.json 2>&1 | head -50

echo ""
echo "===== Payload header type ====="
jq '.data.data[0].payload.header' ./channel-artifacts/lastblock.json 2>&1 | head -20

echo ""
echo "===== Tx type ====="
jq '.data.data[0].payload.data.actions[0].payload.action.endorsed_actions' ./channel-artifacts/lastblock.json 2>&1

echo ""
echo "===== Read/write sets directly ====="
jq '.data.data[0].payload.data.actions[0].payload.action.endorsed_actions[0].proposal_response_payload.extension.results.ns_rwset' ./channel-artifacts/lastblock.json 2>&1 | head -80

echo "===== DONE ====="
