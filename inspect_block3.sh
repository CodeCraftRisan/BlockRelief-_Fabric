#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root
cd /root/fabric-samples/test-network

echo "===== All namespaces in rwset ====="
jq -r '.data.data[0].payload.data.actions[0].payload.action.endorsed_actions[0].proposal_response_payload.extension.results.ns_rwset[] | .namespace' ./channel-artifacts/lastblock.json 2>&1

echo ""
echo "===== blockrelief namespace write set ====="
jq '.data.data[0].payload.data.actions[0].payload.action.endorsed_actions[0].proposal_response_payload.extension.results.ns_rwset[] | select(.namespace=="blockrelief")' ./channel-artifacts/lastblock.json 2>&1

echo "===== DONE ====="
