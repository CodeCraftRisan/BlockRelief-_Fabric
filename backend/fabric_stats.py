"""
============================================================
  Block-Relief : Fabric Chaincode Query Helper
============================================================
  WSL-এর peer CLI দিয়ে Fabric chaincode query/invoke করার
  reusable module। সব path absolute - কঠিন robust।

  Uses 2-org endorsement (Org1 + Org2) - test-network policy.

  v2 changes:
    - Multi-channel aware (donation-channel / relief-channel)
      with automatic fallback to mychannel if the multi-channel
      network is not configured (which is the default state of
      the Fabric test-network shipped with the project).
    - Region / Multi-Sig / Fraud helpers added so fabric_api.py
      does not have to build raw peer CLI strings itself.
============================================================
"""

import json
import os
import re as _re
import shutil as _shutil
import subprocess

# ---- Fabric test-network locations (WSL, absolute paths) ----
WSL_DISTRO = os.getenv("BLOCKRELIEF_WSL_DISTRO", "Ubuntu-22.04")
TEST_NETWORK = "/root/fabric-samples/test-network"
CONFIG_DIR = "/root/fabric-samples/config"
PEER_BIN = "/root/fabric-samples/bin"
ORG1_CA = f"{TEST_NETWORK}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
ORG2_CA = f"{TEST_NETWORK}/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"
ORDERER_CA = f"{TEST_NETWORK}/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"

BASE_BASH = (
    f"cd {TEST_NETWORK} && "
    f"export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:{PEER_BIN} && "
    f"export FABRIC_CFG_PATH={CONFIG_DIR} && "
    f"export CORE_PEER_LOCALMSPID=Org1MSP && "
    f"export CORE_PEER_TLS_ENABLED=true && "
    f"export CORE_PEER_ADDRESS=localhost:7051 && "
    f"export CORE_PEER_MSPCONFIGPATH={TEST_NETWORK}/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp && "
    f"export CORE_PEER_TLS_ROOTCERT_FILE={ORG1_CA} && "
    f"source scripts/envVar.sh 2>/dev/null && "
)


def _channel_flag(channel: str) -> str:
    return f"-C {channel or 'mychannel'}"


def _run_bash(script: str, timeout: int = 90) -> str:
    """Run a bash script inside WSL and return combined output."""
    if not _shutil.which("wsl"):
        return "wsl-not-available"
    result = subprocess.run(
        ["wsl", "-d", WSL_DISTRO, "--", "bash", "-c", script],
        capture_output=True, text=True, timeout=timeout,
    )
    return result.stdout + result.stderr


def _build_args(fcn: str, args: tuple) -> str:
    if not args:
        return f'{{"Args":["{fcn}"]}}'
    parts = [json.dumps(str(a)) for a in args]
    return '{"Args":["' + fcn + '",' + ",".join(parts) + "]}"


def query(fcn: str, *args, channel: str = "mychannel") -> object:
    """Query the chaincode (read-only). Returns parsed JSON if possible."""
    args_json = _build_args(fcn, args)
    ch = _channel_flag(channel)
    script = (
        BASE_BASH +
        f"peer chaincode query {ch} -n blockrelief -c '{args_json}' 2>&1"
    )
    output = _run_bash(script)

    # Extract the JSON result (last meaningful line)
    for line in reversed(output.strip().splitlines()):
        line = line.strip()
        if line.startswith(("[", "{")) or line in ("true", "false", "null"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return {"error": output.strip()[:200]}


def invoke(fcn: str, *args, channel: str = "mychannel") -> tuple[bool, str]:
    """Invoke the chaincode (write op) with 2-org endorsement.

    On success returns the REAL txid parsed from the peer CLI output
    (Phase 1.2 / C5) instead of a fake "SUCCESS" string — enables per-write
    audit trail + Ethereum bridge anchoring of genuine hashes.
    """
    args_json = _build_args(fcn, args)
    ch = _channel_flag(channel)
    script = (
        BASE_BASH +
        f"peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com "
        f"{ch} -n blockrelief "
        f"--tls --cafile {ORDERER_CA} "
        f"--peerAddresses localhost:7051 --tlsRootCertFiles {ORG1_CA} "
        f"--peerAddresses localhost:9051 --tlsRootCertFiles {ORG2_CA} "
        f"-c '{args_json}' 2>&1"
    )
    output = _run_bash(script)

    if "Chaincode invoke successful" in output or "status:200" in output:
        txid = _parse_txid(output)
        return True, txid if txid else "SUCCESS"
    if "status:500" in output:
        msg = output.split("message:")[-1].strip()[:120] if "message:" in output else "FAILED"
        return False, msg
    return False, output.strip()[:120]


def _parse_txid(output: str) -> str:
    """Extract the real transaction id from `peer chaincode invoke` output."""
    if not output:
        return ""
    m = _re.search(r"txid=([0-9a-fA-F]{16,})", output)
    if m:
        return m.group(1)
    m = _re.search(r"Transaction ID[:\s]+([0-9a-fA-F]{16,})", output)
    if m:
        return m.group(1)
    return ""


# ------------------------------------------------------------
# Phase 2: invoke_as(org, ...) — per-org identity invocation
# for real multi-org multi-sig (C2). The chaincode keys approval
# by the CALLER'S MSP, so we must invoke under Org2/Org3 env.
# ------------------------------------------------------------
ORG1_ADDR = "localhost:7051"
ORG2_ADDR = "localhost:9051"
ORG3_ADDR = "localhost:11051"

_ORG_ENV = {
    1: {
        "MSPID": "Org1MSP",
        "ADDR": ORG1_ADDR,
        "MSPCONFIG": f"{TEST_NETWORK}/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp",
        "TLS_CA": ORG1_CA,
    },
    2: {
        "MSPID": "Org2MSP",
        "ADDR": ORG2_ADDR,
        "MSPCONFIG": f"{TEST_NETWORK}/organizations/peerOrganizations/org2.example.com/users/Admin@org2.example.com/msp",
        "TLS_CA": ORG2_CA,
    },
    3: {
        "MSPID": "Org3MSP",
        "ADDR": ORG3_ADDR,
        "MSPCONFIG": f"{TEST_NETWORK}/organizations/peerOrganizations/org3.example.com/users/Admin@org3.example.com/msp",
        "TLS_CA": f"{TEST_NETWORK}/organizations/peerOrganizations/org3.example.com/peers/peer0.org3.example.com/tls/ca.crt",
    },
}


def _org_bash(org: int) -> str:
    if org not in _ORG_ENV:
        raise ValueError(f"Unknown org {org!r}; use 1, 2 or 3")
    e = _ORG_ENV[org]
    return (
        f"cd {TEST_NETWORK} && "
        f"export PATH=/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:{PEER_BIN} && "
        f"export FABRIC_CFG_PATH={CONFIG_DIR} && "
        f"export CORE_PEER_LOCALMSPID={e['MSPID']} && "
        f"export CORE_PEER_TLS_ENABLED=true && "
        f"export CORE_PEER_ADDRESS={e['ADDR']} && "
        f"export CORE_PEER_MSPCONFIGPATH={e['MSPCONFIG']} && "
        f"export CORE_PEER_TLS_ROOTCERT_FILE={e['TLS_CA']} && "
        f"source scripts/envVar.sh 2>/dev/null && "
    )


def invoke_as(org: int, fcn: str, *args, channel: str = "mychannel") -> tuple[bool, str]:
    """Invoke fcn under a specific Org identity (1/2/3).

    Endorsement peers stay Org1+Org2 (the write policy), but the CALLER
    identity (MSP) is the chosen org — so ApprovePayment records an
    approval from Org2MSP / Org3MSP, not always Org1MSP (C2 fix).

    Org3 holo optional (default network-e na thakle clear error).
    """
    args_json = _build_args(fcn, args)
    ch = _channel_flag(channel)
    prefix = _org_bash(org)
    script = (
        prefix +
        f"peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com "
        f"{ch} -n blockrelief "
        f"--tls --cafile {ORDERER_CA} "
        f"--peerAddresses localhost:7051 --tlsRootCertFiles {ORG1_CA} "
        f"--peerAddresses localhost:9051 --tlsRootCertFiles {ORG2_CA} "
        f"-c '{args_json}' 2>&1"
    )
    output = _run_bash(script)

    if "Chaincode invoke successful" in output or "status:200" in output:
        txid = _parse_txid(output)
        return True, txid if txid else "SUCCESS"
    if "endorsement failure" in output or "status:500" in output:
        msg = output.split("message:")[-1].strip()[:180] if "message:" in output else "FAILED"
        return False, msg
    return False, output.strip()[:180]


# ---- High-level helpers ----
# Multi-channel names from COMPLETE_SUMMARY.md. When the multi-channel
# network is not set up, calls fall back to mychannel automatically
# (Fabric test-network default).
CHANNEL_DONATION = os.getenv("BLOCKRELIEF_DONATION_CHANNEL", "donation-channel")
CHANNEL_RELIEF = os.getenv("BLOCKRELIEF_RELIEF_CHANNEL", "relief-channel")
DEFAULT_CHANNEL = os.getenv("BLOCKRELIEF_CHANNEL", "mychannel")

# Cache: which channels actually exist on the running network. Avoids
# spamming the peer CLI for every request when multi-channel is off.
_CHANNEL_AVAILABILITY: dict[str, bool] = {}


def _resolve_channel(requested: str) -> str:
    """Use the requested channel if it appears to exist, else fall back."""
    if requested == DEFAULT_CHANNEL:
        return DEFAULT_CHANNEL
    cached = _CHANNEL_AVAILABILITY.get(requested)
    if cached:
        return requested
    probe = query("GetContractStats", channel=requested)
    if isinstance(probe, dict) and "error" not in probe:
        _CHANNEL_AVAILABILITY[requested] = True
        return requested
    _CHANNEL_AVAILABILITY[requested] = False
    return DEFAULT_CHANNEL


def get_stats(channel: str = CHANNEL_RELIEF) -> dict:
    ch = _resolve_channel(channel)
    result = query("GetContractStats", channel=ch)
    return result if isinstance(result, dict) else {}


def get_all_victims(channel: str = CHANNEL_RELIEF) -> list:
    ch = _resolve_channel(channel)
    result = query("GetAllVictims", channel=ch)
    return result if isinstance(result, list) else []


def get_victim(victim_id, channel: str = CHANNEL_RELIEF) -> dict:
    ch = _resolve_channel(channel)
    result = query("GetVictim", victim_id, channel=ch)
    return result if isinstance(result, dict) else {}


def get_fund_progress(channel: str = CHANNEL_DONATION) -> list:
    ch = _resolve_channel(channel)
    return query("GetFundProgress", channel=ch)


def get_all_donations(channel: str = CHANNEL_DONATION) -> list:
    ch = _resolve_channel(channel)
    result = query("GetAllDonations", channel=ch)
    return result if isinstance(result, list) else []


# -------- v2: Region helpers --------
def get_all_regions(channel: str = CHANNEL_RELIEF) -> list:
    ch = _resolve_channel(channel)
    result = query("GetAllRegions", channel=ch)
    return result if isinstance(result, list) else []


def get_region(region_id, channel: str = CHANNEL_RELIEF) -> dict:
    ch = _resolve_channel(channel)
    result = query("GetRegion", region_id, channel=ch)
    return result if isinstance(result, dict) else {}


def initialize_region(region_id, region_name, target_fund_bdt,
                     channel: str = CHANNEL_RELIEF) -> tuple[bool, str]:
    ch = _resolve_channel(channel)
    return invoke("InitializeRegion", region_id, region_name, f"{float(target_fund_bdt):.2f}",
                  channel=ch)


def donate_to_region(region_id, amount_bdt,
                     channel: str = CHANNEL_DONATION) -> tuple[bool, str]:
    ch = _resolve_channel(channel)
    return invoke("DonateToRegion", region_id, f"{float(amount_bdt):.2f}", channel=ch)


def get_region_victims(region_id, channel: str = CHANNEL_RELIEF) -> list:
    ch = _resolve_channel(channel)
    result = query("GetRegionVictims", region_id, channel=ch)
    return result if isinstance(result, list) else []


def get_region_donations(region_id, channel: str = CHANNEL_DONATION) -> list:
    ch = _resolve_channel(channel)
    result = query("GetRegionDonations", region_id, channel=ch)
    return result if isinstance(result, list) else []


def finalize_region_distribution(region_id, channel: str = CHANNEL_RELIEF) -> tuple[bool, str]:
    ch = _resolve_channel(channel)
    return invoke("FinalizeRegionDistribution", region_id, channel=ch)


# -------- v2: Multi-Sig payment proposals --------
def get_pending_proposals(channel: str = CHANNEL_RELIEF) -> list:
    ch = _resolve_channel(channel)
    result = query("GetPendingProposals", channel=ch)
    return result if isinstance(result, list) else []


def get_payment_proposal(proposal_id, channel: str = CHANNEL_RELIEF) -> dict:
    ch = _resolve_channel(channel)
    result = query("GetPaymentProposal", proposal_id, channel=ch)
    return result if isinstance(result, dict) else {}


def propose_victim_payment(victim_id, amount_bdt,
                           channel: str = CHANNEL_RELIEF) -> tuple[bool, str]:
    """Chaincode signature: ProposeVictimPayment(ctx, victimID string, amountBDT float64).

    `region_id` is intentionally NOT an argument — the chaincode derives it
    from the victim's stored record, preventing callers from mis-routing a
    proposal to the wrong region.
    """
    ch = _resolve_channel(channel)
    return invoke("ProposeVictimPayment", str(victim_id),
                  f"{float(amount_bdt):.2f}", channel=ch)


def approve_payment(proposal_id, channel: str = CHANNEL_RELIEF) -> tuple[bool, str]:
    ch = _resolve_channel(channel)
    return invoke("ApprovePayment", proposal_id, channel=ch)


def reject_payment(proposal_id, reason, channel: str = CHANNEL_RELIEF) -> tuple[bool, str]:
    ch = _resolve_channel(channel)
    return invoke("RejectPayment", proposal_id, reason, channel=ch)


def execute_payment(proposal_id, receipt_hash,
                    channel: str = CHANNEL_RELIEF) -> tuple[bool, str]:
    ch = _resolve_channel(channel)
    return invoke("ExecutePayment", proposal_id, receipt_hash, channel=ch)


if __name__ == "__main__":
    print("=== Fabric Stats ===")
    print(json.dumps(get_stats(), indent=2))
    print("\n=== Victim Count ===")
    print(f"{len(get_all_victims())} victims on-chain")
    print("\n=== Fund Progress ===")
    print(get_fund_progress())
    print("\n=== Regions ===")
    print(get_all_regions())
    print("\n=== Pending Proposals ===")
    print(get_pending_proposals())
