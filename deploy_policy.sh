#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root

cd /root/fabric-samples/test-network

echo "===== DOWN ====="
./network.sh down 2>&1 | tail -2

echo "===== UP + CHANNEL ====="
./network.sh up createChannel -c mychannel 2>&1 | grep -E "Channel '.*' created|error" | tail -2

echo "===== DEPLOY with EXPLICIT POLICY ====="
./network.sh deployCC -ccn blockrelief -ccp /root/chaincode-blockrelief -ccl go \
  -ccep "AND('Org1MSP.peer','Org2MSP.peer')" 2>&1 | grep -E "Committed chaincode definition|error" | tail -3

echo "===== VERIFY POLICY ====="
export FABRIC_CFG_PATH=/root/fabric-samples/config
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_ADDRESS=localhost:7051
export CORE_PEER_MSPCONFIGPATH=/root/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp
export CORE_PEER_TLS_ROOTCERT_FILE=/root/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt
peer lifecycle chaincode querycommitted --channelID mychannel --name blockrelief \
  --cafile /root/fabric-samples/test-network/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem -O json 2>&1 | python3 -c "import sys,json; d=json.load(sys.stdin); print('ENDORSEMENT POLICY:', d.get('signaturePolicy', 'n/a'))" 2>/dev/null || echo "json parse failed"

echo "===== DONE ====="
