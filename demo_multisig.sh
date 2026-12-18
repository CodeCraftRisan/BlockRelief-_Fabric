#!/bin/bash
# BlockRelief : Multi-Sig Demo (Phase 2) — real 2-of-3 approval
#
# Requires: chaincode redeployed with Phase 1 fixes; ledger: regions
# finalized (distributed=true) but victims NOT yet paid (propose targets
# unpaid victims). Works with default 2-org network: 2 distinct MSP
# approvals satisfy the 2-of-3 quorum.
#
# Flows (paper evidence):
#   (a) propose V004 -> Org1 approve -> Org2 approve -> Org1 execute -> PAID
#   (b) propose V005 -> Org2 approve -> Org2 REJECT(reason) -> REJECTED
#   (c) propose V006 -> Org1 approve only -> stays PENDING (2/3 not reached)
#   (d) propose V006 -> Org1 approve AGAIN -> "already approved" error
#
# Run: bash /mnt/e/BlockRelief-Fabric - Copy/demo_multisig.sh
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

TEST="/root/fabric-samples/test-network"
cd "$TEST" || exit 1
export FABRIC_CFG_PATH="$TEST/../config"

CA_ORG1="$TEST/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
CA_ORG2="$TEST/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
CA_ORDERER="$TEST/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"

MSP1="$TEST/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp"
MSP2="$TEST/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp"

run_as() { # org 1/2 ; args-json
  local org=$1 args=$2
  local MSP ADDR CA MSPID
  case "$org" in
    1) MSP="$MSP1"; ADDR="localhost:7051"; CA="$CA_ORG1"; MSPID="Org1MSP";;
    2) MSP="$MSP2"; ADDR="localhost:9051"; CA="$CA_ORG2"; MSPID="Org2MSP";;
  esac
  export CORE_PEER_LOCALMSPID="$MSPID"
  export CORE_PEER_TLS_ENABLED=true
  export CORE_PEER_ADDRESS="$ADDR"
  export CORE_PEER_MSPCONFIGPATH="$MSP"
  export CORE_PEER_TLS_ROOTCERT_FILE="$CA"
  peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
    -C mychannel -n blockrelief \
    --tls --cafile "$CA_ORDERER" \
    "--peerAddresses" localhost:7051 "--tlsRootCertFiles" "$CA_ORG1" \
    "--peerAddresses" localhost:9051 "--tlsRootCertFiles" "$CA_ORG2" \
    -c "$args" 2>&1
}

query() {
  export CORE_PEER_LOCALMSPID="Org1MSP"
  export CORE_PEER_TLS_ENABLED=true
  export CORE_PEER_ADDRESS="localhost:7051"
  export CORE_PEER_MSPCONFIGPATH="$MSP1"
  export CORE_PEER_TLS_ROOTCERT_FILE="$CA_ORG1"
  peer chaincode query -C mychannel -n blockrelief -c "$1" 2>&1
}

echo "===== STATE BEFORE ====="
query '{"Args":["GetContractStats"]}'
query '{"Args":["GetPendingProposals"]}'

echo ""
echo "################ (a) V004: propose -> Org1 + Org2 approve -> execute ################"
run_as 1 "{\"Args\":[\"ProposeVictimPayment\",\"V004\",\"648.10\"]}"
sleep 3
PID=$(query '{"Args":["GetPendingProposals"]}' | grep -oE 'PAY-V004-[0-9]+' | head -1)
echo "Proposal ID: $PID"
run_as 1 "{\"Args\":[\"ApprovePayment\",\"$PID\"]}" ; sleep 3
run_as 2 "{\"Args\":[\"ApprovePayment\",\"$PID\"]}" ; sleep 3
query "{\"Args\":[\"GetPaymentProposal\",\"$PID\"]}"
RH=$(python3 -c "import hashlib;print(hashlib.sha256(b'$PID').hexdigest())")
run_as 1 "{\"Args\":[\"ExecutePayment\",\"$PID\",\"$RH\"]}" ; sleep 3
echo "--- V004 after execute:"
query "{\"Args\":[\"GetVictim\",\"V004\"]}"

echo ""
echo "################ (b) V005: Org2 approve -> Org2 REJECT ################"
run_as 1 "{\"Args\":[\"ProposeVictimPayment\",\"V005\",\"577.79\"]}"
sleep 3
PID2=$(query '{"Args":["GetPendingProposals"]}' | grep -oE 'PAY-V005-[0-9]+' | head -1)
run_as 2 "{\"Args\":[\"ApprovePayment\",\"$PID2\"]}" ; sleep 3
run_as 2 "{\"Args\":[\"RejectPayment\",\"$PID2\",\"manual admin review required\"]}" ; sleep 3
query "{\"Args\":[\"GetPaymentProposal\",\"$PID2\"]}"

echo ""
echo "################ (c) V006: 1 approval only -> stays PENDING ################"
run_as 1 "{\"Args\":[\"ProposeVictimPayment\",\"V006\",\"851.51\"]}"
sleep 3
PID3=$(query '{"Args":["GetPendingProposals"]}' | grep -oE 'PAY-V006-[0-9]+' | head -1)
run_as 1 "{\"Args\":[\"ApprovePayment\",\"$PID3\"]}" ; sleep 3
query "{\"Args\":[\"GetPaymentProposal\",\"$PID3\"]}"

echo ""
echo "################ (d) V006: same-org double approve -> error expected ################"
echo ">>> Org1 approve AGAIN on $PID3 (expect 'already approved'):"
run_as 1 "{\"Args\":[\"ApprovePayment\",\"$PID3\"]}"

echo ""
echo "===== STATE AFTER ====="
query '{"Args":["GetContractStats"]}'
query '{"Args":["GetPendingProposals"]}'
echo "===== MULTI-SIG DEMO DONE ====="