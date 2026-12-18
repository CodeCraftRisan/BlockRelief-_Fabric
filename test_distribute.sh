#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

CA_ORG1="$PWD/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
CA_ORG2="$PWD/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
CA_ORDERER="$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"

echo "========== STATE BEFORE =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "========== TEST 1: FinalizeDistribution =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["FinalizeDistribution"]}'
sleep 4

echo ""
echo "========== TEST 2: GetContractStats after finalize =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "========== TEST 3: Try RegisterVictim again (should FAIL - already distributed) =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["RegisterVictim","3","SYLHET","aaaa1111bbbb2222","New Person","60.00","1500.00","VALID"]}'
sleep 2

echo ""
echo "========== TEST 4: WithdrawReserve =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["WithdrawReserve","SYLHET","5000.00","Emergency flood relief"]}'
sleep 4

echo ""
echo "========== TEST 5: GetContractStats after reserve withdraw =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "========== TEST 6: GetDistributionProgress =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetDistributionProgress"]}'

echo "===== DONE ====="
