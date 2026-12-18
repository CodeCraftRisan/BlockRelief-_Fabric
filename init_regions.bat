@echo off
echo ============================================
echo   Initializing Regions on Fabric Blockchain
echo ============================================
echo.

wsl -d Ubuntu -- bash -c "
cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH=\"$PWD/../config\"
source scripts/envVar.sh
setGlobals 1

CA_ORDERER=\"$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem\"
CA_ORG1=\"$PWD/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt\"
CA_ORG2=\"$PWD/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt\"

echo [1/5] Initializing SYLHET...
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile \"$CA_ORDERER\" \
  --peerAddresses localhost:7051 --tlsRootCertFiles \"$CA_ORG1\" \
  --peerAddresses localhost:9051 --tlsRootCertFiles \"$CA_ORG2\" \
  -c '{\"Args\":[\"InitializeRegion\",\"SYLHET\",\"Sylhet\",\"1000000\"]}' 2>&1 | grep -E 'Chaincode invoke successful|status:200|already exists'

echo [2/5] Initializing KURIGRAM...
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile \"$CA_ORDERER\" \
  --peerAddresses localhost:7051 --tlsRootCertFiles \"$CA_ORG1\" \
  --peerAddresses localhost:9051 --tlsRootCertFiles \"$CA_ORG2\" \
  -c '{\"Args\":[\"InitializeRegion\",\"KURIGRAM\",\"Kurigram\",\"800000\"]}' 2>&1 | grep -E 'Chaincode invoke successful|status:200|already exists'

echo [3/5] Initializing SUNAMGANJ...
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile \"$CA_ORDERER\" \
  --peerAddresses localhost:7051 --tlsRootCertFiles \"$CA_ORG1\" \
  --peerAddresses localhost:9051 --tlsRootCertFiles \"$CA_ORG2\" \
  -c '{\"Args\":[\"InitializeRegion\",\"SUNAMGANJ\",\"Sunamganj\",\"700000\"]}' 2>&1 | grep -E 'Chaincode invoke successful|status:200|already exists'

echo [4/5] Initializing NETROKONA...
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile \"$CA_ORDERER\" \
  --peerAddresses localhost:7051 --tlsRootCertFiles \"$CA_ORG1\" \
  --peerAddresses localhost:9051 --tlsRootCertFiles \"$CA_ORG2\" \
  -c '{\"Args\":[\"InitializeRegion\",\"NETROKONA\",\"Netrokona\",\"600000\"]}' 2>&1 | grep -E 'Chaincode invoke successful|status:200|already exists'

echo [5/5] Initializing FENI...
peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
  -C mychannel -n blockrelief \
  --tls --cafile \"$CA_ORDERER\" \
  --peerAddresses localhost:7051 --tlsRootCertFiles \"$CA_ORG1\" \
  --peerAddresses localhost:9051 --tlsRootCertFiles \"$CA_ORG2\" \
  -c '{\"Args\":[\"InitializeRegion\",\"FENI\",\"Feni\",\"500000\"]}' 2>&1 | grep -E 'Chaincode invoke successful|status:200|already exists'

echo.
echo ============================================
echo   Regions Initialized Successfully!
echo ============================================
"

echo.
pause
