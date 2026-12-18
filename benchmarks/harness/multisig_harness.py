#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
============================================================
  Block-Relief : Multi-Sig Benchmark Harness (Phase 3)
============================================================
  Caliper dependent flows (propose->approve->execute) awkward,
  so we drive the peer CLI directly (through fabric_stats) with
  asyncio concurrency.

  Flow per payment: Org1 propose -> Org1 approve -> Org2 approve
  (2 distinct MSP = 2-of-3 quorum) -> Org1 execute.

  NOTE: peer chaincode invoke returns after endorsement, not commit;
  we poll the proposal state after each write so timing reflects
  actual committed state (no stale reads).

  Usage:
    python benchmarks/harness/multisig_harness.py --dry-run
    python benchmarks/harness/multisig_harness.py --n 20 --concurrency 4 --start 60
============================================================
"""

import argparse
import asyncio
import hashlib
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))
import fabric_stats

_DRY = False


def _propose(vid):
    return fabric_stats.invoke("ProposeVictimPayment", vid, "1500.00")


def _get_pid(vid):
    pending = fabric_stats.get_pending_proposals()
    cands = [p for p in pending if p.get("victimID") == vid and p.get("status") == "PENDING"]
    if not cands:
        return ""
    for p in cands[::-1]:
        if not p.get("approvals"):
            return p["proposalID"]
    return cands[-1]["proposalID"]


def _approve(org, pid):
    return fabric_stats.invoke_as(org, "ApprovePayment", pid)


def _execute(pid):
    h = hashlib.sha256(pid.encode()).hexdigest()
    return fabric_stats.invoke_as(1, "ExecutePayment", pid, h)


def _wait(pid, expect, timeout=25):
    """Poll proposal until expect(proposal) true (commit propagation)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        p = fabric_stats.get_payment_proposal(pid)
        if isinstance(p, dict) and expect(p):
            return True
        time.sleep(1)
    return False


async def _run_one(i, start_vid):
    vid = f"V{(i + start_vid):03d}"
    t0 = time.time()
    if _DRY:
        return True, time.time() - t0

    ok1, _ = _propose(vid)
    if not ok1:
        return False, time.time() - t0
    pid = ""
    for _ in range(8):
        pid = _get_pid(vid)
        if pid:
            break
        await asyncio.sleep(2)
    if not pid:
        return False, time.time() - t0

    _approve(1, pid)
    if not _wait(pid, lambda p: bool(p.get("approvals", {}).get("Org1MSP"))):
        return False, time.time() - t0
    _approve(2, pid)
    if not _wait(pid, lambda p: p.get("approvalCount", 0) >= 2):
        return False, time.time() - t0
    ok4, _ = _execute(pid)
    return bool(ok4), time.time() - t0


async def main():
    global _DRY
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--start", type=int, default=60, help="victim index offset")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    _DRY = args.dry_run

    sem = asyncio.Semaphore(args.concurrency)

    async def worker(i):
        async with sem:
            return await _run_one(i, args.start)

    t0 = time.time()
    results = await asyncio.gather(*[worker(i) for i in range(args.n)])
    wall = time.time() - t0

    ok_n = sum(1 for ok, _ in results if ok)
    lats = [dt for ok, dt in results if ok]

    print("\n===== MULTI-SIG HARNESS RESULTS =====")
    print(f"  flows        : {ok_n}/{args.n}")
    print(f"  wall time    : {wall:.2f}s")
    if lats:
        print(f"  e2e mean     : {st.mean(lats)*1000:.0f} ms")
        print(f"  e2e p95      : {sorted(lats)[int(len(lats)*0.95)-1]*1000:.0f} ms")
    print(f"  throughput   : {args.n / max(wall, 0.001):.2f} e2e/s")
    print("======================================")


if __name__ == "__main__":
    _DRY = False
    asyncio.run(main())