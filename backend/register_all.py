"""
============================================================
  Block-Relief : Register all victims on Hyperledger Fabric
============================================================
  Reads blockchain_registration_input.csv and registers every
  affected beneficiary on the Fabric test network via the
  peer CLI (2-org endorsement: Org1 + Org2).

  Usage:
    python backend/register_all.py [--limit N]

  The NID column already contains a privacy-safe hash and is
  passed straight through as the identityHash.

  === FIX (v2) ===
  আগের early-stop condition শুধু প্রতি ১০তম index-এ চেক হতো
  (`idx % 10 == 0`), ফলে খারাপ situation-এও একসাথে অনেক
  failure জমে যেতে পারত থামার আগে। এখন প্রতিটা iteration-এ
  চেক হয়, এবং threshold configurable (--fail-threshold)।

  === v2 integration ===
  প্রতিটা victim-কে chaincode-এ পাঠানোর আগে ML fraud detector
  (Isolation Forest, fraud_detector.py) দিয়ে re-score করা হয়।
  CSV-তে Fraud_Status column আগে থেকে থাকলেও সেটা override করা
  যায় --skip-fraud দিয়ে।
============================================================
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))

# Windows console (cp1252) crashes on Bengali/unicode output (→, victim names).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ---- Paths ----
DEFAULT_CSV = PROJECT_DIR.parent / "data" / "blockchain_registration_input.csv"
# FIX: helper used to be hard-coded to "/mnt/e/BlockRelief-Fabric - Copy/",
# which breaks on any other checkout/path. Resolve the real path via
# `wslpath` (Windows path → /mnt/... inside WSL), with an env-var override.
# NOTE: probes run as direct argv (no `bash -c`) — wsl.exe arg interop does
# not reliably preserve shell metacharacters.
WSL_DISTRO = os.getenv("BLOCKRELIEF_WSL_DISTRO", "Ubuntu-22.04")
_DEFAULT_HELPER = PROJECT_DIR.parent / "register_one.sh"


def _wsl_argv(*args: str) -> tuple[int, str]:
    """Run argv inside WSL, return (returncode, combined output)."""
    try:
        probe = subprocess.run(
            ["wsl", "-d", WSL_DISTRO, "--", *args],
            capture_output=True, text=True, timeout=30,
        )
        return probe.returncode, (probe.stdout + probe.stderr).strip()
    except Exception:
        return 1, ""


def _resolve_helper() -> str:
    """Find register_one.sh inside WSL: env override → wslpath(this repo's
    register_one.sh) → historical '/mnt/e/BlockRelief-Fabric - Copy/'."""
    env = os.getenv("BLOCKRELIEF_REGISTER_HELPER", "")
    if env:
        return env
    # wslpath -u converts the Windows path of THIS project's script.
    win_posix = _DEFAULT_HELPER.resolve().as_posix()
    rc, converted = _wsl_argv("/usr/bin/wslpath", "-u", win_posix)
    if rc == 0 and converted.startswith("/"):
        rc2, _ = _wsl_argv("/usr/bin/test", "-f", converted)
        if rc2 == 0:
            return converted
    fallback = "/mnt/e/BlockRelief-Fabric - Copy/register_one.sh"
    rc3, _ = _wsl_argv("/usr/bin/test", "-f", fallback)
    if rc3 == 0:
        return fallback
    return str(_DEFAULT_HELPER)


HELPER = _resolve_helper()
LOG_PATH = PROJECT_DIR / "registration_log_fabric.csv"

WSL_BASE = ["wsl", "-d", WSL_DISTRO, "--", "bash", HELPER]


def invoke_register(victim_id: str, region_id: str, identity_hash: str, name: str,
                    score: float, amount_bdt: float, fraud_status: str) -> tuple[bool, str]:
    """Call the Fabric peer CLI via WSL. Returns (success, detail)."""
    cmd = WSL_BASE + [victim_id, region_id, identity_hash, name,
                      f"{score:.2f}", f"{amount_bdt:.2f}", fraud_status]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    except Exception as exc:
        return False, f"ERROR: {exc}"

    output = (result.stdout + result.stderr)

    if "Chaincode invoke successful" in output or "status:200" in output:
        return True, "REGISTERED"
    if "Duplicate victim identity" in output or "already registered" in output:
        return True, "SKIPPED (duplicate)"
    if "endorsement failure" in output or "status:500" in output:
        msg = output.split("message:")[-1].strip()[:80] if "message:" in output else "FAILED"
        return False, msg
    return False, output[:80].replace("\n", " ")


def score_victim(name: str, score: float, region_count: int, timestamp: str = "") -> tuple[str, str]:
    """Run the Isolation Forest fraud model. Falls back to VALID on error.

    Phase 3 / C3 fix: passes the victim's actual registration timestamp so
    the `registration_hour` feature is deterministic (not datetime.now()).
    """
    try:
        from fraud_detector import check_victim_fraud
        vd = {"name": name, "score": score}
        if timestamp:
            vd["timestamp"] = timestamp
        status, explanation = check_victim_fraud(vd, region_count)
        return status, explanation
    except Exception as exc:
        return "VALID", f"fraud_detector unavailable: {exc}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", default=str(DEFAULT_CSV))
    parser.add_argument("--limit", type=int, default=0, help="0 = all")
    parser.add_argument("--start", type=int, default=0, help="start index")
    parser.add_argument("--fail-threshold", type=int, default=5,
                        help="stop after this many consecutive/real failures")
    parser.add_argument("--skip-fraud", action="store_true",
                        help="use Fraud_Status from CSV without re-scoring")
    args = parser.parse_args()

    df = pd.read_csv(args.csv)
    if args.limit:
        df = df.iloc[args.start:args.start + args.limit]
    else:
        df = df.iloc[args.start:]

    total = len(df)
    print("=" * 60)
    print(f"BLOCK-RELIEF : FABRIC VICTIM REGISTRATION (v2 + ML fraud)")
    print(f"Total to register: {total}")
    print(f"Channel: mychannel | Chaincode: blockrelief | Endorsement: Org1+Org2")
    print(f"Fail threshold: {args.fail_threshold} (checked every attempt)")
    print(f"ML fraud check : {'DISABLED' if args.skip_fraud else 'ENABLED'}")
    print("=" * 60)

    logs = []
    ok = 0
    skip = 0
    fail = 0
    flagged = 0
    consecutive_fail = 0
    start_time = time.time()

    # region_victim_count tracking (kept in memory)
    region_seen: dict[str, int] = {}

    for idx, row in df.iterrows():
        vid = str(row["Victim_ID"]).strip()
        nid = str(row["NID"]).strip()
        name = str(row["Name"]).strip()
        score = float(row["Vulnerability_Score"])
        amount = float(row["Allocated_Fund_BDT"])
        region_id = str(row.get("RegionID", "SYLHET")).strip()

        region_count = region_seen.get(region_id, 0)
        if args.skip_fraud:
            fraud_status = str(row.get("Fraud_Status", "VALID")).strip()
            fraud_reason = "skipped (--skip-fraud)"
        else:
            timestamp = str(row.get("Registration_Timestamp", "")).strip()
            fraud_status, fraud_reason = score_victim(name, score, region_count, timestamp)

        # NOTE (Phase 1/run-01 fix): FLAGGED victims ARE registered on-chain
        # with fraudStatus="FLAGGED" so the 90% victim-pool allocation math
        # stays exactly consistent (FinalizeRegionDistribution validates sum
        # allocations == 0.9×target). The fraud signal is advisory: final
        # payment safety is enforced by the 2-of-3 multi-sig approval, and a
        # FLAGGED victim will require admin review there. (Previously the
        # victim was held off-chain, breaking the pool accounting.)
        success, detail = invoke_register(vid, region_id, nid, name, score, amount, fraud_status)
        region_seen[region_id] = region_count + 1

        if fraud_status == "FLAGGED":
            flagged += 1
            print(f"\n[FLAGGED→registered] victim {vid} ({name}) — {fraud_reason}")

        if success and detail.startswith("SKIPPED"):
            skip += 1
            status = "SKIPPED"
            consecutive_fail = 0
        elif success:
            ok += 1
            status = "REGISTERED"
            consecutive_fail = 0
        else:
            fail += 1
            consecutive_fail += 1
            status = "FAILED"

        logs.append({"Victim_ID": vid, "Name": name, "Score": score,
                     "Amount_BDT": amount, "RegionID": region_id,
                     "Fraud_Status": fraud_status, "Fraud_Reason": fraud_reason,
                     "Status": status, "Detail": detail})

        # Progress (flagged victims ARE registered now, so no double count)
        done = ok + skip + fail
        pct = done / total * 100
        elapsed = time.time() - start_time
        rate = done / max(elapsed, 0.1)
        eta = (total - done) / max(rate, 0.01) / 60
        print(f"\r[{pct:5.1f}%] Registered: {ok} | Skipped: {skip} | "
              f"Flagged: {flagged} | Failed: {fail} | ETA: {eta:.1f} min"
              + (" " * 20), end="", flush=True)

        if consecutive_fail >= args.fail_threshold:
            print(f"\n\n[STOP] {consecutive_fail} consecutive failures - "
                  f"check the network before continuing.")
            break

        time.sleep(0.3)

    print("\n" + "=" * 60)
    print("REGISTRATION COMPLETE")
    print(f"  Registered : {ok}")
    print(f"  Skipped    : {skip}")
    print(f"  Flagged    : {flagged} (registered with fraudStatus=FLAGGED — "
          f"final payment safety via 2-of-3 multi-sig)")
    print(f"  Failed     : {fail}")
    print(f"  Time       : {(time.time()-start_time)/60:.1f} min")
    print("=" * 60)

    # Append (not overwrite) so chunked/resumable runs keep full history;
    # verify_all.py counts REGISTERED rows across the whole log.
    if LOG_PATH.exists():
        old = pd.read_csv(LOG_PATH)
        pd.concat([old, pd.DataFrame(logs)], ignore_index=True).to_csv(LOG_PATH, index=False)
    else:
        pd.DataFrame(logs).to_csv(LOG_PATH, index=False)
    print(f"Log saved -> {LOG_PATH}")


if __name__ == "__main__":
    main()
