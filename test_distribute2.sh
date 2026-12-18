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

echo "========== 1. Donate 100000 more (reach target 1,000,000) =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["Donate","100000"]}'
sleep 4

echo ""
echo "========== 2. GetFundProgress (should be 100%) =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetFundProgress"]}'

echo ""
echo "========== 3. FinalizeDistribution =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["FinalizeDistribution"]}'
sleep 4

echo ""
echo "========== 4. GetContractStats after finalize =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "========== 5. Try RegisterVictim (should FAIL - already distributed) =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["RegisterVictim","4","SYLHET","cccc3333dddd4444","Test","50.00","1000.00","VALID"]}'
sleep 2

echo ""
echo "========== 6. WithdrawReserve (reserve = 100,000) =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["WithdrawReserve","SYLHET","5000.00","Emergency flood relief"]}'
sleep 4

echo ""
echo "========== 7. GetContractStats after reserve withdraw =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo "===== DONE ====="
