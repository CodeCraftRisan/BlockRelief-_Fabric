#!/bin/bash
# ============================================================
# BlockRelief - Full v2 Network Orchestrator (WSL)
# ============================================================
# Brings up the test-network, optionally adds Org3, creates the
# donation-channel + relief-channel, and deploys the v2 chaincode
# with explicit 2-org endorsement + private data collection config.
#
# Usage:
#   wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric\ -\ Copy/deploy_v2.sh
#
#   Or in pieces:
#     --no-org3           skip Org3 setup
#     --no-multichannel   skip donation-channel + relief-channel
#     --no-chaincode      skip chaincode deploy (use existing)
# ============================================================

set -e

PROJECT_DIR=""
if [[ -d "/mnt/e/BlockRelief-Fabric - Copy" ]]; then
    PROJECT_DIR="/mnt/e/BlockRelief-Fabric - Copy"
elif [[ -d "/mnt/e/BlockRelief-Fabric" ]]; then
    PROJECT_DIR="/mnt/e/BlockRelief-Fabric"
fi
if [[ -z "$PROJECT_DIR" ]]; then
    echo "FATAL: project root not on /mnt/e"
    exit 1
fi

WITH_ORG3=1
WITH_MULTICHANNEL=1
WITH_CHAINCODE=1
for arg in "$@"; do
    case "$arg" in
        --no-org3)          WITH_ORG3=0 ;;
        --no-multichannel)  WITH_MULTICHANNEL=0 ;;
        --no-chaincode)     WITH_CHAINCODE=0 ;;
    esac
done

TEST_NETWORK=/root/fabric-samples/test-network
export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/fabric-samples/bin
export FABRIC_CFG_PATH=/root/fabric-samples/config

echo "=== BlockRelief v2 Network Orchestrator ==="
echo "Project: $PROJECT_DIR"
echo "Test net: $TEST_NETWORK"
echo "Org3 : $WITH_ORG3 | Multi-channel : $WITH_MULTICHANNEL | Chaincode : $WITH_CHAINCODE"
echo ""

# 1. Bring up basic test-network (if docker containers missing)
cd $TEST_NETWORK
if [[ -z "$(docker ps -q -f name=peer0.org1.example.com 2>/dev/null | head -1)" ]]; then
    echo "[1/4] ./network.sh up createChannel -ca ..."
    ./network.sh up createChannel -c mychannel -ca
else
    echo "[1/4] test-network already running"
fi

# 2. Add Org3 (Bank) — optional
if [[ $WITH_ORG3 -eq 1 ]]; then
    echo ""
    echo "[2/4] Adding Org3 (Bank) ..."
    # The setup_org3.sh script assumes the YAML is inside the test-network's
    # organizations/cryptogen/ directory. Copy from the project if missing.
    ORG3_YAML_SRC="$PROJECT_DIR/network/org3/crypto-config-org3.yaml"
    ORG3_YAML_DST="$TEST_NETWORK/organizations/cryptogen/crypto-config-org3.yaml"
    if [[ -f "$ORG3_YAML_SRC" && ! -f "$ORG3_YAML_DST" ]]; then
        mkdir -p "$TEST_NETWORK/organizations/cryptogen"
        cp "$ORG3_YAML_SRC" "$ORG3_YAML_DST"
        echo "  Copied crypto-config-org3.yaml into test-network"
    fi

    # Check if peer0.org3 already running (idempotent re-runs)
    if docker ps --format '{{.Names}}' | grep -q '^peer0\.org3\.example\.com$'; then
        echo "  peer0.org3 already running — skipping container setup"
    else
        bash "$PROJECT_DIR/network/org3/setup_org3.sh" 2>&1 || \
            echo "  Org3 setup script returned non-zero (check output above)"
    fi
else
    echo "[2/4] Org3 skipped (--no-org3)"
fi

# 3. Multi-channel
if [[ $WITH_MULTICHANNEL -eq 1 ]]; then
    echo ""
    echo "[3/4] Multi-channel setup..."
    bash "$PROJECT_DIR/network/channels/create_channels.sh"
else
    echo "[3/4] Multi-channel skipped (--no-multichannel)"
fi

# 4. Chaincode deploy
if [[ $WITH_CHAINCODE -eq 1 ]]; then
    echo ""
    echo "[4/4] Deploying v2 chaincode (blockrelief)..."
    rm -rf /root/chaincode-blockrelief
    mkdir -p /root/chaincode-blockrelief
    cp -r "$PROJECT_DIR/chaincode/blockrelief/"* /root/chaincode-blockrelief/
    cd /root/chaincode-blockrelief

    # Try with private data collections config if present; else plain deploy.
    if [[ -f "./collections_config.json" ]]; then
        ./network.sh deployCC -ccn blockrelief \
            -ccp /root/chaincode-blockrelief -ccl go \
            -ccv 1.1 \
            -ccep "AND('Org1MSP.peer','Org2MSP.peer')" \
            --collections-config ./collections_config.json 2>&1 | tail -15
    else
        ./network.sh deployCC -ccn blockrelief \
            -ccp /root/chaincode-blockrelief -ccl go \
            -ccv 1.1 \
            -ccep "AND('Org1MSP.peer','Org2MSP.peer')" 2>&1 | tail -15
    fi

    # If multi-channel enabled, also deploy to donation-channel + relief-channel
    if [[ $WITH_MULTICHANNEL -eq 1 ]]; then
        echo "[4b] Deploy chaincode to donation-channel & relief-channel..."
        bash "$PROJECT_DIR/network/channels/deploy_chaincode.sh" || \
            echo "⚠️  multi-channel deploy failed — falling back to mychannel"
    fi
fi

echo ""
echo "=== BlockRelief v2 Network Orchestrator: DONE ==="
echo "Next: python backend/register_all.py"