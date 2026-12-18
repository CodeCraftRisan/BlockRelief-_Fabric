#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
cd /root/fabric-samples/test-network

echo "===== 1. DOWN (clean old state) ====="
./network.sh down 2>&1 | tail -3

echo "===== 2. UP + CREATE CHANNEL ====="
./network.sh up createChannel -c mychannel 2>&1 | grep -E "Channel '.*' created|Network fabric_test|Created|peer0|orderer|error|Error|FAIL" | tail -15

echo "===== 3. CHANNEL CHECK ====="
docker ps --format "{{.Names}} {{.Status}}" 2>&1

echo "===== DONE ====="
