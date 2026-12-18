#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root

cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

echo "========== GetContractStats (should show victimCount: 420) =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetContractStats"]}'

echo ""
echo "========== Verify random victims all exist =========="
for id in 1 42 100 150 200 250 300 350 400 420; do
  RESULT=$(peer chaincode query -C mychannel -n blockrelief -c "{\"Args\":[\"GetVictim\",\"$id\"]}" 2>&1)
  if echo "$RESULT" | grep -q "victimID"; then
    echo "Victim $id: EXISTS ✅"
  else
    echo "Victim $id: MISSING ❌"
  fi
done

echo ""
echo "========== Count via GetAllVictims (length check) =========="
peer chaincode query -C mychannel -n blockrelief -c '{"Args":["GetAllVictims"]}' 2>&1 | python -c "import sys,json; data=json.load(sys.stdin); print('Total victims in state:', len(data))" 2>&1

echo "===== DONE ====="
