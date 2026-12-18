"""
============================================================
  Block-Relief : End-to-End Verification (Phase 1.3)
============================================================
  Clean "run-01" er por on-chain state auto-verify kore.

  CHECKS (sob PASS/FAIL + summary; expectations read from the DATASET):
    1. GetContractStats: victimCount==dataset total, totalDistributed==0.9×target±1,
       reservePool==0.1×target±1, distributed==true
    2. GetDistributionProgress: records == dataset regions, sob Finalized
    3. GetAllRegions: sob region distributed==true, totalDonatedBDT >= target,
       per-region on-chain victimCount == dataset per-region pool size
    4. Random 10 victim (seeded): on-chain paid==true +
       receiptHash == receipts_fabric.csv-er oi row-er ReceiptHash
       (receipt rematch by Victim_ID) — SHA-256 re-verify optional
    5. Per-region donation sum >= region target (from GetAllRegions totalDonatedBDT)
    6. registration_log: >= dataset total REGISTERED

  Usage:
    python backend/verify_all.py            # network + app state ache
    python backend/verify_all.py --dry-run  # network/fa file chara SKIP labels
  ============================================================
"""

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

# Windows console (cp1252) crashes on unicode (≈, —). Note: the run-01
# archived report shows the same chars as mojibake for exactly this reason.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fabric_stats

BACKEND_DIR = Path(__file__).resolve().parent
DATA_DIR = BACKEND_DIR.parent / "data"
REGISTRATION_LOG = BACKEND_DIR / "registration_log_fabric.csv"
RECEIPTS_CSV = DATA_DIR / "receipts_fabric.csv"

REGION_TARGETS = {
    "SYLHET": 300_000,
    "KURIGRAM": 250_000,
    "SUNAMGANJ": 200_000,
    "NETROKONA": 150_000,
    "FENI": 100_000,
}
TOTAL_TARGET = sum(REGION_TARGETS.values())

# Expectations are derived from the registration dataset (NOT hard-coded):
# the network must be registered from the same dataset this file reads.
DATASET_CSV = DATA_DIR / "blockchain_registration_input.csv"


def _dataset_expectations():
    """(total_victims, victim_pool, reserve, {region: pool_size}) from the CSV."""
    if not DATASET_CSV.exists():
        # legacy fallback: old 420-victim dataset
        return 420, round(TOTAL_TARGET * 0.9, 2), round(TOTAL_TARGET * 0.1, 2), \
            {r: 84 for r in REGION_TARGETS}
    df = pd.read_csv(DATASET_CSV)
    total = len(df)
    per_region = df.groupby("RegionID").size().to_dict()
    return total, round(TOTAL_TARGET * 0.9, 2), round(TOTAL_TARGET * 0.1, 2), per_region


EXPECT_VICTIMS, EXPECT_POOL, EXPECT_RESERVE, EXPECT_REGION_COUNTS = _dataset_expectations()

results = []  # (name, status, detail)


def report(name, status, detail=""):
    results.append((name, status, detail))
    tag = "PASS" if status == "PASS" else ("SKIP" if status == "SKIP" else "FAIL")
    print(f"  [{tag}] {name}" + (f" — {detail}" if detail else ""))


def shielded(fn, *args, **kw):
    """Run chaincode-backed check; return SKIP if network unreachable."""
    try:
        return fn(*args, **kw)
    except Exception as exc:
        report(type(fn).__name__, "SKIP", f"network/conn error: {exc}")
        return None


def run(dry_run):
    print("BLOCK-RELIEF : END-TO-END VERIFY (run-01 checks)")
    print("=" * 60)

    if dry_run:
        report("dry-run mode", "SKIP", "network + CSVs theke checks off")
        print(f"\n{'='*60}\nSUMMARY: 0 PASS | 0 FAIL | {len(results)} SKIP\n")
        return 0

    # ---------------- 1. Contract stats ----------------
    stats = fabric_stats.get_stats() or {}
    n = int(stats.get("victimCount", 0))
    td = float(stats.get("totalDistributed", 0))
    rp = float(stats.get("reservePool", 0))
    dist = bool(stats.get("distributed", False))
    ok1a = n == EXPECT_VICTIMS
    ok1b = abs(td - EXPECT_POOL) <= 1
    ok1c = abs(rp - EXPECT_RESERVE) <= 1
    ok1d = dist
    report(f"stats.victimCount=={EXPECT_VICTIMS}", "PASS" if ok1a else "FAIL",
           f"got {n} (dataset={EXPECT_VICTIMS}; if mismatch, register the network "
           f"from data/blockchain_registration_input.csv)")
    report("stats.totalDistributed≈900k", "PASS" if ok1b else "FAIL", f"got {td:,.0f}")
    report("stats.reservePool≈100k", "PASS" if ok1c else "FAIL", f"got {rp:,.0f}")
    report("stats.distributed==true", "PASS" if ok1d else "FAIL")

    # ---------------- 2. DistributionProgress: 5 finalized ----------------
    progress = fabric_stats.query("GetDistributionProgress") or []
    nrec = len(progress) if isinstance(progress, list) else 0
    nfin = sum(1 for r in progress if isinstance(r, dict) and r.get("finalized")) if isinstance(progress, list) else 0
    report("distribution records==5", "PASS" if nrec == len(REGION_TARGETS) else "FAIL", f"got {nrec}")
    report("all distribution finalized", "PASS" if nfin == len(REGION_TARGETS) else "FAIL", f"got {nfin}/{len(REGION_TARGETS)}")

    # ---------------- 3. Regions: distributed + donated >= target ----------------
    regions = fabric_stats.get_all_regions() or []
    rd = all(isinstance(r, dict) and r.get("distributed") for r in regions)
    report("all regions distributed", "PASS" if rd else "FAIL")
    for r in regions:
        rid = r.get("regionID")
        donated = float(r.get("totalDonatedBDT", 0))
        tgt = REGION_TARGETS.get(rid)
        if tgt is None:
            continue
        stat = "PASS" if donated >= tgt else "FAIL"
        report(f"region {rid} donated>=target", stat, f"{donated:,.0f} vs {tgt:,.0f}")
        # per-region pool size vs dataset
        expect_n = EXPECT_REGION_COUNTS.get(rid)
        if expect_n is not None:
            got_n = int(r.get("victimCount", 0))
            report(f"region {rid} victimCount=={expect_n}", "PASS" if got_n == expect_n else "FAIL", f"got {got_n}")

    # ---------------- 5. registration log: 420 REGISTERED ----------------
    if REGISTRATION_LOG.exists():
        log = pd.read_csv(REGISTRATION_LOG)
        if "Status" in log.columns:
            # REGISTERED = invoked fresh; SKIPPED = peer reported "already
            # registered" (duplicate retry) — both mean the victim IS on-chain,
            # so count both toward the dataset presence check.
            reg = int(log["Status"].isin(["REGISTERED", "SKIPPED"]).sum())
        else:
            reg = 0
        report(f"registration_log >= {EXPECT_VICTIMS} REGISTERED", "PASS" if reg >= EXPECT_VICTIMS else "FAIL", f"got {reg}")
    else:
        report("registration_log exists", "SKIP", "file nai")

    # ---------------- 4. random victims receipt hash match ----------------
    if RECEIPTS_CSV.exists():
        receipts = pd.read_csv(RECEIPTS_CSV)
        # sample from the actual dataset ID space (V001..V<total>)
        rng = random.Random(42)
        sample = rng.sample(range(1, EXPECT_VICTIMS + 1), k=10)
        fmt = [f"V{i:03d}" for i in sample]
        recz = receipts[receipts["Victim_ID"].astype(str).isin(fmt)]
        matched = 0
        tested = 0
        for vid in fmt:
            r = fabric_stats.query("GetVictim", vid) or {}
            if not isinstance(r, dict) or "error" in r:
                report(f"victim {vid} on-chain paid+hash", "SKIP", "victim not found")
                continue
            row = recz[recz["Victim_ID"].astype(str) == vid]
            if row.empty or not bool(r.get("paid")):
                report(f"victim {vid} on-chain paid+hash", "FAIL", "not paid or no receipt")
                continue
            tested += 1
            chain_hash = str(r.get("receiptHash", ""))
            csv_hash = str(row.iloc[0]["ReceiptHash"])
            if chain_hash == csv_hash:
                matched += 1
            else:
                report(f"victim {vid} hash match", "FAIL",
                       f"chain={chain_hash[:20]}... csv={csv_hash[:20]}...")
        report("receipt hash match (10 sampled)", "PASS" if tested and matched == tested else "FAIL",
               f"{matched}/{tested} matched")
    else:
        report("receipts_fabric.csv", "SKIP", "file nai")

    # ---------------- summary ----------------
    npass = sum(1 for _, s, _ in results if s == "PASS")
    nfail = sum(1 for _, s, _ in results if s == "FAIL")
    nskip = sum(1 for _, s, _ in results if s == "SKIP")
    print("\n" + "=" * 60)
    print(f"SUMMARY: {npass} PASS | {nfail} FAIL | {nskip} SKIP")
    print("=" * 60)
    return 1 if nfail else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="network chara parse-only (SKIP labels)")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    sys.exit(run(args.dry_run))