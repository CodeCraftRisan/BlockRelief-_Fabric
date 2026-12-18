#!/bin/bash
# BlockRelief : Lifecycle for run-01 (Phase 1.3)
# Region-targeted donations (SCOPE.md §4 scheme) then global finalize.
# Order: [regions initialized] -> [victims registered] -> this script
#   DonateToRegion per region to reach each target -> FinalizeDistribution (fail-fast)
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

PROJECT_DIR=""
if [ -d "/mnt/e/BlockRelief-Fabric - Copy" ]; then
    PROJECT_DIR="/mnt/e/BlockRelief-Fabric - Copy"
elif [ -d "/mnt/e/BlockRelief-Fabric" ]; then
    PROJECT_DIR="/mnt/e/BlockRelief-Fabric"
else
    echo "x Project directory not found"
    exit 1
fi

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

CA_ORG1="$PWD/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
CA_ORG2="$PWD/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
CA_ORDERER="$PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"

INVOKE() {
  peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
    -C mychannel -n blockrelief \
    --tls --cafile "$CA_ORDERER" \
    --peerAddresses localhost:7051 --tlsRootCertFiles "$CA_ORG1" \
    --peerAddresses localhost:9051 --tlsRootCertFiles "$CA_ORG2" \
    -c "$1" 2>&1
}

echo "===== 1. STATE BEFORE (expect 420 victims) ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "===== 2. DonateToRegion (reach each target; sum 1,000,000) ====="
for pair in "SYLHET 300000" "KURIGRAM 250000" "SUNAMGANJ 200000" "NETROKONA 150000" "FENI 100000"; do
  set -- $pair
  R=$1; A=$2
  echo "--- DonateToRegion $R $A ---"
  INVOKE "{\"Args\":[\"DonateToRegion\",\"$R\",\"$A\"]}" | grep -E "Chaincode invoke successful|status:200|txid=" || echo "invoke returned non-success"
  sleep 3
done

echo ""
echo "===== 3. Fund progress (per-region target reached?) ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetFundProgress"]}'

echo ""
echo "===== 4. FinalizeDistribution (fail-fast — all regions must finalize) ====="
INVOKE '{"Args":["FinalizeDistribution"]}'
sleep 4

echo ""
echo "===== 5. Final state (expect totalDistributed 900000, reserve 100000) ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "===== 6. Distribution progress (5 records) ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetDistributionProgress"]}'

echo ""
echo "===== 7. Regions state ====="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetAllRegions"]}'

echo "===== LIFECYCLE DONE (run-01) ====="