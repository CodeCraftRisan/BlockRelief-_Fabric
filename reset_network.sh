#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root
cd /root/fabric-samples/test-network

echo "===== Reset network ====="
./network.sh down 2>&1 | tail -3
./network.sh up createChannel -c mychannel 2>&1 | grep -E "Channel '.*' created|error|Error" | tail -3

echo ""
echo "===== Deploy blockrelief chaincode ====="
./network.sh deployCC -ccn blockrelief -ccp /root/chaincode-blockrelief -ccl go 2>&1 | grep -E "Committed chaincode definition for chaincode 'blockrelief'|error|Error|Deploying" | tail -5

echo "===== NETWORK READY ====="
