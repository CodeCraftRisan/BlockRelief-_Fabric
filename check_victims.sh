#!/bin/bash
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export HOME=/root
cd /root/fabric-samples/test-network
export FABRIC_CFG_PATH="$PWD/../config"
source scripts/envVar.sh
setGlobals 1

echo "===== Check victims at intervals ====="
for id in 10 50 100 150 200 250 300 350 400 415 416 417 418 419 420; do
  RESULT=$(peer chaincode query -C mychannel -n blockrelief -c "{\"Args\":[\"GetVictim\",\"$id\"]}" 2>&1)
  if echo "$RESULT" | grep -q "victimID"; then
    echo "Victim $id: EXISTS ✅"
  else
    echo "Victim $id: MISSING ❌"
  fi
done

echo "===== DONE ====="
