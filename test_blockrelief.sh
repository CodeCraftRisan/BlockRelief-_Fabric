#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

# TLS certs for both orgs
CA_ORG1="$PWD/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
CA_ORG2="$PWD/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
CA_ORDERER="$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"

echo "========== TEST 1: RegisterVictim (BOTH orgs endorse) =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["RegisterVictim","1","SYLHET","8ee8573a3d5d9269d9611cbdb88a131c169de64e5fc9ac4458ab63982c895381","Hasan Begum","82.32","3756.00","VALID"]}'
sleep 4

echo ""
echo "========== TEST 2: GetVictim (query victim 1) =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetVictim","1"]}'

echo ""
echo "========== TEST 3: RegisterVictim (duplicate identity - should FAIL now) =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["RegisterVictim","2","SYLHET","8ee8573a3d5d9269d9611cbdb88a131c169de64e5fc9ac4458ab63982c895381","Fake","70.00","2000.00","VALID"]}'
sleep 2

echo ""
echo "========== TEST 4: RegisterVictim victim 2 (unique) =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["RegisterVictim","2","SYLHET","d06a36bdc1f60dfc1f197117e371ee4579238e6917054334a1b2c95909567d03","Rahim Uddin","77.06","3519.00","VALID"]}'
sleep 4

echo ""
echo "========== TEST 5: Donate 900000 BDT =========="
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile "$CA_ORDERER" \
  --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
  --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
  -c '{"Args":["Donate","900000"]}'
sleep 4

echo ""
echo "========== TEST 6: GetContractStats =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "========== TEST 7: GetVictim 2 =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetVictim","2"]}'

echo "===== ALL TESTS DONE ====="
