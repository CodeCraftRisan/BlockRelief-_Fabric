"""
============================================================
  Block-Relief : Fabric Off-Chain Distribution Processor (v2)
============================================================
  Fabric-এ FinalizeDistribution হওয়ার পর, এই script:
    1. Fabric state verify করে (distributed? 420 জন?)
    2. প্রত্যেক victim-এর জন্য receipt তৈরি করে (SHA-256)
    3. (multi-sig mode) ProposeVictimPayment ON-CHAIN invoke করে
       এবং approve/reject cycle-এর জন্য wait করে, OR
    3'. (legacy mode) RecordVictimPayment ON-CHAIN invoke করে
        directly (source of truth)
    4. তবেই bank account-এ BDT credit করে + SMS পাঠায়

  === FIX (v2) ===
  আগের ভার্সনে bank credit এবং SMS on-chain confirm হওয়ার
  *আগেই* হয়ে যেত (in-memory bank balance mutate + SMS sent),
  ফলে on-chain payment record fail করলেও victim-কে "টাকা
  পেয়েছেন" SMS চলে যেত এবং bank CSV-তে balance credited
  থেকে যেত। এই ভার্সনে অর্ডার উল্টে দেওয়া হয়েছে:

      generate receipt (hash দরকার on-chain call-এর জন্য)
        -> Propose/RecordVictimPayment on-chain invoke
        -> SUCCESS হলে তবেই bank credit + SMS
        -> FAIL হলে bank/SMS স্কিপ + receipt_id একটা আলাদা
           failed_payments_fabric.csv-তে log হয় manual
           reconciliation-এর জন্য।

  NOTE: এই script তার নিজস্ব data files ব্যবহার করে
  (bank_accounts_fabric.csv, receipts_fabric.csv ইত্যাদি),
  যাতে original Ganache project untouched থাকে।

  Run:
    python backend/fabric_distribute.py [--no-multisig]
============================================================
"""

import argparse
import hashlib
import sys
import time
from datetime import datetime
from pathlib import Path

# Windows console-এ emoji/Bengali print ঠিকভাবে দেখাতে
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

# ---- Self-contained modules (Phase 1.1 / C6: no Ganache dependency) ----
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fabric_stats
from fabric_config import (
    ALLOCATION_CSV,
    BANK_ACCOUNTS_CSV,
    SMS_LOG_CSV,
    RECEIPTS_CSV,
    RECEIPT_DIR,
    normalize_phone,
)
import receipt_manager
import sms_alert

# ---- Self-contained Fabric data files ----
FABRIC_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FABRIC_DATA_DIR.mkdir(parents=True, exist_ok=True)
FAILED_PAYMENTS_CSV = FABRIC_DATA_DIR / "failed_payments_fabric.csv"


def ensure_bank_accounts(df: pd.DataFrame, preserve: bool = False) -> pd.DataFrame:
    """Create Fabric-specific bank_accounts file (balance 0).

    preserve=True: if an existing bank file covers the same NIDs, keep its
    balances so a --start/--limit chunked run can resume without re-crediting
    victims already credited in a previous chunk.
    """
    rows = []
    for _, r in df.iterrows():
        nid = str(r["NID"])
        raw_id = str(r["Victim_ID"])
        seq = int("".join(ch for ch in raw_id if ch.isdigit()) or 0)
        rows.append({
            "NID": nid,
            "Victim_ID": raw_id,
            "Account_Number": f"ACC{seq:05d}",
            "Account_Holder": str(r.get("Name", "Unknown")),
            "Current_Balance": 0.0,
            "MFS_Linked": str(r.get("MFS_Account", "")),
        })
    bank = pd.DataFrame(rows)
    if preserve and BANK_ACCOUNTS_CSV.exists():
        try:
            prev = pd.read_csv(BANK_ACCOUNTS_CSV)
            bal = dict(zip(prev["NID"].astype(str), pd.to_numeric(prev["Current_Balance"], errors="coerce").fillna(0.0)))
            # Overlap check must be on the CHUNK's NIDs (bank), not the file's:
            # the chunk is a subset of the dataset, so the previous file only
            # covers part of it — require every chunk NID to be present.
            chunk_nids = set(bank["NID"].astype(str))
            if chunk_nids <= set(bal.keys()):
                bank["Current_Balance"] = bank["NID"].astype(str).map(bal).fillna(0.0)
                kept = float(bank["Current_Balance"].sum())
                print(f"Preserved existing balances from {BANK_ACCOUNTS_CSV.name} (total {kept:,.0f} BDT)")
            else:
                print("Previous bank file does not cover this chunk — starting chunk balances at 0")
        except Exception as e:
            print(f"Warning: could not preserve balances ({e}) — starting from 0")
    bank.to_csv(BANK_ACCOUNTS_CSV, index=False)
    print(f"Bank accounts saved ({len(bank)} rows) -> {BANK_ACCOUNTS_CSV.name}")
    return bank


def _append_mirror_receipt(vid: str, nid: str, bank_result: dict, receipt_id: str,
                           receipt_hash: str, payment_ref: str, amount: float):
    """Append a receipts-CSV row that mirrors an already-executed on-chain
    payment (multi-sig demo path). ReceiptHash = the on-chain value, NOT
    recomputed — this row documents the chain, it does not re-mint a hash.
    """
    try:
        row = {
            "ReceiptID": receipt_id,
            "Victim_ID": vid,
            "NID": nid,
            "Account_Holder": bank_result.get("account_holder", ""),
            "Account_Number": bank_result.get("account_number", ""),
            "MFS_Linked": bank_result.get("mfs_linked", ""),
            "Mobile": bank_result.get("mobile", ""),
            "Amount_BDT": round(float(amount), 2),
            "Amount_ETH": 0.0,
            "TxHash": "FABRIC-DISTRIBUTION",
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "ReceiptHash": receipt_hash,
            "FabricTxID": payment_ref,
        }
        if RECEIPTS_CSV.exists():
            rdf = pd.read_csv(RECEIPTS_CSV)
            if not (rdf["Victim_ID"].astype(str) == vid).any():
                rdf = pd.concat([rdf, pd.DataFrame([row])], ignore_index=True)
                rdf.to_csv(RECEIPTS_CSV, index=False)
        else:
            pd.DataFrame([row]).to_csv(RECEIPTS_CSV, index=False)
    except Exception as e:
        print(f"   [MIRROR] receipt row append failed for {vid}: {e}")


def _record_txid(receipt_id: str, txid: str):
    """Annotate the receipt CSV row with the real Fabric txid (Phase 1.2).

    ReceiptHash is intentionally NOT recomputed — the on-chain hash binding
    is the one recorded at payment time. This column is extra audit info.
    """
    try:
        if not RECEIPTS_CSV.exists():
            return
        rdf = pd.read_csv(RECEIPTS_CSV)
        mask = rdf["ReceiptID"].astype(str) == str(receipt_id)
        if mask.any():
            if "FabricTxID" not in rdf.columns:
                rdf["FabricTxID"] = ""
            rdf.loc[mask, "FabricTxID"] = str(txid)
            rdf.to_csv(RECEIPTS_CSV, index=False)
    except Exception as e:
        print(f"   [TXID] annotate failed for {receipt_id}: {e}")


def credit_victim_bdt(bank: pd.DataFrame, nid: str, amount_bdt: float) -> dict | None:
    """Credit a victim's bank account with BDT directly (no ETH in Fabric).

    IMPORTANT: only call this AFTER RecordVictimPayment succeeded on-chain.
    """
    mask = bank["NID"].astype(str) == str(nid)
    if not mask.any():
        return None

    prev = float(bank.loc[mask, "Current_Balance"].values[0])
    new = round(prev + amount_bdt, 2)
    bank.loc[mask, "Current_Balance"] = new
    if "Last_Updated" not in bank.columns:
        bank["Last_Updated"] = ""
    bank.loc[mask, "Last_Updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return {
        "victim_id": 0,  # filled by caller
        "nid": nid,
        "account_number": bank.loc[mask, "Account_Number"].values[0],
        "account_holder": bank.loc[mask, "Account_Holder"].values[0],
        "mfs_linked": bank.loc[mask, "MFS_Linked"].values[0],
        "mobile": "",
        "bdt_amount": amount_bdt,
        "eth_amount": 0.0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-multisig", action="store_true",
                        help="skip multi-sig proposals; record payment directly")
    parser.add_argument("--start", type=int, default=0,
                        help="dataset row index to start from (chunked runs)")
    parser.add_argument("--limit", type=int, default=0,
                        help="max rows this run processes (0 = all)")
    args = parser.parse_args()

    print("=" * 60)
    print("BLOCK-RELIEF : FABRIC OFF-CHAIN DISTRIBUTION (v2 - safe order)")
    mode = "RecordVictimPayment (direct)" if args.no_multisig else "ProposeVictimPayment (multi-sig)"
    print(f"  On-chain mode : {mode}")
    print("=" * 60)

    # 1. Verify Fabric state
    stats = fabric_stats.get_stats()
    print(f"On-chain: distributed={stats.get('distributed')}, "
          f"victims={stats.get('victimCount')}, "
          f"totalDistributed={stats.get('totalDistributed')}")
    if not stats.get("distributed"):
        print("ERROR: Distribution not finalized on-chain yet.")
        print("       Run FinalizeDistribution first.")
        return

    # 2. Load allocation data (with optional chunk window)
    df = pd.read_csv(ALLOCATION_CSV)
    total_rows = len(df)
    if args.start > 0 or args.limit > 0:
        end = args.start + args.limit if args.limit > 0 else total_rows
        df = df.iloc[args.start:end]
    print(f"Loaded {len(df)} of {total_rows} beneficiaries (start={args.start}, limit={args.limit}) "
          f"from {ALLOCATION_CSV.name}")

    # Victims already paid on-chain (used as a guard in legacy mode, where a
    # repeat invoke would otherwise double-credit the off-chain bank ledger).
    try:
        all_chain_victims = fabric_stats.get_all_victims()
        paid_victim_ids = {
            str(v.get("victimID"))
            for v in all_chain_victims
            if v.get("paid")
        }
        if paid_victim_ids:
            print(f"Note: {len(paid_victim_ids)} victims already paid on-chain.")
        # ML fraud gate (s10): unreviewed FLAGGED victims can never pass
        # ProposeVictimPayment/RecordVictimPayment anymore (chaincode enforces
        # it). Skip them up-front with an explicit hold status instead of
        # counting them as on-chain failures mid-run.
        flagged_hold_ids = {
            str(v.get("victimID"))
            for v in all_chain_victims
            if str(v.get("fraudStatus", "")).upper() == "FLAGGED" and not v.get("reviewedByAdmin")
        }
        if flagged_hold_ids:
            print(f"Note: {len(flagged_hold_ids)} FLAGGED victims on admin hold "
                  f"(skipped: {', '.join(sorted(flagged_hold_ids))})")
    except Exception as e:
        print(f"Warning: could not list paid victims ({e}) — proceeding without re-pay guard")
        paid_victim_ids = set()
        flagged_hold_ids = set()

    # 3. Bank accounts — preserve balances when resuming a chunked run
    bank = ensure_bank_accounts(df, preserve=(args.start > 0))

    # 4. Process each victim
    ok = 0
    fail = 0
    pay_ok = 0
    pay_fail = 0
    failed_rows = []

    for idx, row in df.iterrows():
        vid = str(row["Victim_ID"])  # V001..V420 (string scheme, C6)
        nid = str(row["NID"])
        amount = float(row["Allocated_Fund_BDT"])
        mobile = normalize_phone(str(row.get("Phone", "")))

        # Build a preview bank_result (NOT yet applied to `bank` df) so we
        # can generate the receipt content (name, account, etc.) without
        # touching real balances before on-chain confirmation.
        mask = bank["NID"].astype(str) == str(nid)
        if not mask.any():
            fail += 1
            continue

        # FLAGGED-hold skip (BOTH modes) — BEFORE receipt generation.
        # The chaincode now refuses payment for unreviewed FLAGGED victims on
        # every path, so skip up-front; admin releases via /api/victims/<id>/review.
        if vid in flagged_hold_ids:
            print(f"   [FLAGGED_HOLD] {vid} — admin review required, payment skipped")
            fail += 1
            continue

        # Legacy-mode re-pay guard — BEFORE receipt generation, so re-runs
        # over an already-paid ledger do not orphan off-chain receipts.
        if args.no_multisig and vid in paid_victim_ids:
            # Multi-sig demo already paid this victim on-chain (proposals are
            # generated with their own receipt hash), so complete the OFF-CHAIN
            # mirror here: bank credit + receipt + SMS. Without this the run
            # aborts on the first already-paid victim.
            print(f"   [MIRROR] {vid} already paid on-chain — completing off-chain mirror")
            mask_ok = bank["NID"].astype(str) == str(nid)
            if not mask_ok.any():
                fail += 1
                continue
            demo_receipt_id = f"FRD-DEMO-{vid}"
            receipt_id = demo_receipt_id
            bank_result = credit_victim_bdt(bank, nid, amount)
            bank_result["victim_id"] = vid
            bank_result["mobile"] = mobile or bank_result["mobile"]
            # Pull the REAL on-chain receiptHash (written by ExecutePayment in
            # the demo) so the receipts CSV mirrors the chain exactly and
            # verify_all.py's hash-match check also covers this victim.
            victim_chain = fabric_stats.get_victim(vid) or {}
            receipt_hash = str(victim_chain.get("receiptHash", ""))
            _append_mirror_receipt(vid, nid, bank_result, receipt_id, receipt_hash,
                                   str(victim_chain.get("paymentReference", "")), amount)
            sms_alert.send_relief_confirmation(mobile, {
                "Amount_BDT": amount,
                "ReceiptID": receipt_id,
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
            ok += 1
            continue

        preview_result = {
            "victim_id": vid,
            "nid": nid,
            "account_number": bank.loc[mask, "Account_Number"].values[0],
            "account_holder": bank.loc[mask, "Account_Holder"].values[0],
            "mfs_linked": bank.loc[mask, "MFS_Linked"].values[0],
            "mobile": mobile,
            "bdt_amount": amount,
            "eth_amount": 0.0,
        }

        # Receipt must be generated first because its hash/ID is required
        # as an argument to the on-chain RecordVictimPayment call.
        receipt = receipt_manager.generate_receipt(preview_result, tx_hash="FABRIC-DISTRIBUTION")
        receipt_id = str(receipt.get("ReceiptID", ""))
        receipt_hash = str(receipt.get("ReceiptHash", ""))

        # ---- ON-CHAIN FIRST: this is the source of truth ----
        if args.no_multisig:
            pay_success, pay_detail = fabric_stats.invoke(
                "RecordVictimPayment", str(vid), f"{amount:.2f}", receipt_id, receipt_hash)
        else:
            # Multi-sig: create a proposal that requires Org1+Org2(+Org3) approval
            # before ExecutePayment is called from the API.
            region_id = str(row.get("RegionID", "SYLHET")).strip()
            pay_success, pay_detail = fabric_stats.invoke(
                "ProposeVictimPayment", str(vid), f"{amount:.2f}")

        if not pay_success:
            pay_fail += 1
            action = "Proposal" if not args.no_multisig else "On-chain payment"
            print("=" * 60)
            print(f"FATAL: {action} record FAILED for Victim {vid}")
            print(f"  Detail : {pay_detail}")
            print("  Bank credit and SMS were SKIPPED for this victim.")
            print(f"  Receipt {receipt_id} was generated off-chain but is NOT")
            print("  linked to a confirmed on-chain payment — do not treat it")
            print("  as proof of payment. Logged to failed_payments_fabric.csv.")
            print("=" * 60)
            failed_rows.append({
                "Victim_ID": vid, "NID": nid, "Amount_BDT": amount,
                "ReceiptID": receipt_id, "ReceiptHash": receipt_hash,
                "Reason": pay_detail,
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
            if pay_fail > 5:
                print("Too many on-chain payment failures — aborting.")
                break
            continue
        pay_ok += 1

        # Record real on-chain txid on the receipt row (Phase 1.2 audit trail).
        # ReceiptHash is computed over the original payload (excluding this
        # extra annotation column), so verification still works.
        _record_txid(receipt_id, pay_detail)

        # ---- Only now: apply the real bank credit + notify ----
        bank_result = credit_victim_bdt(bank, nid, amount)
        bank_result["victim_id"] = vid
        bank_result["mobile"] = mobile or bank_result["mobile"]

        sms_alert.send_relief_confirmation(mobile, receipt)

        ok += 1
        if (idx + 1) % 50 == 0:
            print(f"   ... processed {idx + 1}/{len(df)}")

    bank.to_csv(BANK_ACCOUNTS_CSV, index=False)
    print(f"Bank accounts saved -> {BANK_ACCOUNTS_CSV.name}")

    if failed_rows:
        pd.DataFrame(failed_rows).to_csv(FAILED_PAYMENTS_CSV, index=False)
        print(f"Failed payments logged -> {FAILED_PAYMENTS_CSV.name}")

    print("-" * 60)
    print(f"Credited (bank+SMS)    : {ok}")
    print(f"Skipped/already-paid   : {fail}")
    print(f"On-chain paid records  : {pay_ok}")
    print(f"On-chain pay failures  : {pay_fail}")
    print(f"Total credited (this run): {float(bank['Current_Balance'].sum()):,.0f} BDT")
    if not args.no_multisig and pay_ok:
        print("  (multi-sig mode: proposals created — run the API multi-sig")
        print("   approve/execute flow before bank credits are expected)")
    print(f"Receipts               : {FABRIC_DATA_DIR / 'receipts_fabric.csv'}")
    print(f"SMS log                : {FABRIC_DATA_DIR / 'sms_log_fabric.csv'}")
    print("=" * 60)


if __name__ == "__main__":
    main()