"""
============================================================
  Block-Relief : Fabric Reserve Withdrawal (Admin Off-Chain Settlement)
============================================================
  Fabric-এ চেইনকোডে native currency নেই, তাই WithdrawReserve
  chaincode function শুধু on-chain ledger state আপডেট করে
  (ReservePoolBDT -> 0) এবং ReserveWithdrawn event emit করে —
  এটাই Fabric-এর সঠিক pattern (audit trail on-chain, প্রকৃত
  টাকা movement off-chain)।

  এই script সেই on-chain event-এর জন্য off-chain settlement
  অংশ সম্পন্ন করে:
    1. Fabric state verify করে (distributed? reserve > 0?)
    2. WithdrawReserve invoke করে (reason সহ) — ON-CHAIN FIRST
    3. সাকসেস হলে তবেই admin/organization bank account-এ
       reserve amount credit করে (off-chain reserve ledger)
    4. Tamper-proof receipt + log তৈরি করে

  Run:
    python backend/withdraw_reserve.py --reason "Operational cost Q1"
============================================================
"""

import argparse
import hashlib
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fabric_stats

FABRIC_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FABRIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
RESERVE_LOG_CSV = FABRIC_DATA_DIR / "reserve_withdrawals_fabric.csv"


def load_reserve_log() -> pd.DataFrame:
    if RESERVE_LOG_CSV.exists():
        return pd.read_csv(RESERVE_LOG_CSV)
    return pd.DataFrame(columns=[
        "WithdrawalID", "Timestamp", "AmountBDT", "Reason",
        "RegionID", "TxDetail", "ReceiptHash",
    ])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reason", required=True,
                        help="Audit reason for the withdrawal (required on-chain too)")
    parser.add_argument("--region", default="SYLHET",
                        help="Region to withdraw reserve from (default SYLHET)")
    parser.add_argument("--amount", type=float, default=0,
                        help="Amount to withdraw (default = whole region reserve)")
    args = parser.parse_args()

    print("=" * 60)
    print("BLOCK-RELIEF : RESERVE WITHDRAWAL (off-chain settlement)")
    print("=" * 60)

    # 1. Verify Fabric state first
    stats = fabric_stats.get_stats()
    reserve = float(stats.get("reservePool", 0))
    print(f"On-chain: distributed={stats.get('distributed')}, "
          f"reservePool={reserve:,.2f} BDT (region={args.region})")

    if not stats.get("distributed"):
        print("ERROR: Distribution not finalized on-chain yet. Nothing to withdraw.")
        return
    if reserve <= 0:
        print("ERROR: Reserve pool is already 0 (or already withdrawn).")
        return

    amount = args.amount if args.amount > 0 else reserve

    # 2. ON-CHAIN FIRST — this is the source of truth
    #    Chaincode signature: WithdrawReserve(regionID, amountBDT, reason)
    print(f"Invoking WithdrawReserve(region={args.region}, amount={amount:.2f}, reason=\"{args.reason}\") ...")
    success, detail = fabric_stats.invoke(
        "WithdrawReserve", args.region.upper(), f"{amount:.2f}", args.reason)
    if not success:
        print("=" * 60)
        print(f"FATAL: on-chain WithdrawReserve FAILED")
        print(f"  Detail : {detail}")
        print("  No off-chain settlement was performed.")
        print("=" * 60)
        sys.exit(1)

    print(f"On-chain confirmed: {detail}")

    # 3. Only now: record the off-chain settlement (admin/org account)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    withdrawal_id = f"RWD-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    raw = f"{withdrawal_id}|{amount:.2f}|{args.reason}|{timestamp}"
    receipt_hash = hashlib.sha256(raw.encode()).hexdigest()

    log = load_reserve_log()
    row = {
        "WithdrawalID": withdrawal_id,
        "Timestamp": timestamp,
        "AmountBDT": round(amount, 2),
        "Reason": args.reason,
        "RegionID": args.region.upper(),
        "TxDetail": detail,
        "ReceiptHash": receipt_hash,
    }
    log = pd.concat([log, pd.DataFrame([row])], ignore_index=True)
    log.to_csv(RESERVE_LOG_CSV, index=False)

    # 4. Confirm final on-chain state
    final_stats = fabric_stats.get_stats()

    print("-" * 60)
    print(f"Withdrawal ID   : {withdrawal_id}")
    print(f"Amount settled  : {reserve:,.2f} BDT")
    print(f"Receipt hash    : {receipt_hash}")
    print(f"Reserve on-chain now : {final_stats.get('reservePool', 0)} BDT")
    print(f"Log saved -> {RESERVE_LOG_CSV.name}")
    print("=" * 60)


if __name__ == "__main__":
    main()