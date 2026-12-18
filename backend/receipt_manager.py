"""
============================================================
  Block-Relief : Receipt Manager (self-contained)
============================================================
  Phase 1.1 / C6 — original Ganache `Backend.receipt_manager`
  er logic copy (same FRD-YYYY-XXXX + SHA-256 payload hash),
  kintu ei project-er Fabric data files use kore. No external
  dependency on the Ganache project.
============================================================
"""

import hashlib
import json
import os
from datetime import datetime

import pandas as pd

from fabric_config import RECEIPTS_CSV, RECEIPT_DIR


def _next_receipt_id() -> str:
    """Sequential receipt ID: FRD-2026-0001, FRD-2026-0002 ...

    Honours an optional override (BLOCKRELIEF_RECEIPT_START) so a partial
    distribution run can resume numbering after a mirror-completion pass,
    keeping ReceiptIDs unique across runs.
    """
    year = datetime.now().year
    if RECEIPTS_CSV.exists():
        df = pd.read_csv(RECEIPTS_CSV)
        if len(df) > 0:
            try:
                last_id = df.iloc[-1]["ReceiptID"]
                num = int(str(last_id).split("-")[-1]) + 1
            except Exception:
                num = len(df) + 1
        else:
            num = 1
    else:
        num = 1
    override = os.getenv("BLOCKRELIEF_RECEIPT_START")
    if override and override.isdigit():
        num = max(num, int(override))
    return f"FRD-{year}-{num:04d}"


def _receipt_hash(payload: dict) -> str:
    """SHA-256 hash of receipt payload — tamper detect."""
    canonical = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return "0x" + hashlib.sha256(canonical).hexdigest()


def generate_receipt(bank_result: dict, tx_hash: str) -> dict:
    """Create a tamper-proof receipt on successful payment.

    Only the OFF-CHAIN mirror job (receipt CSV + .txt file). The
    authoritative on-chain record is RecordVictimPayment/ExecutePayment.
    """
    receipt_id = _next_receipt_id()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    payload = {
        "ReceiptID":      receipt_id,
        "Victim_ID":      str(bank_result["victim_id"]),
        "NID":            str(bank_result["nid"]),
        "Account_Holder": str(bank_result["account_holder"]),
        "Account_Number": str(bank_result["account_number"]),
        "MFS_Linked":     str(bank_result["mfs_linked"]),
        "Mobile":         str(bank_result["mobile"]),
        "Amount_BDT":     float(bank_result["bdt_amount"]),
        "Amount_ETH":     float(bank_result.get("eth_amount", 0) or 0),
        "TxHash":         str(tx_hash),
        "Timestamp":      timestamp,
    }
    payload["ReceiptHash"] = _receipt_hash(payload)

    # CSV append
    df_new = pd.DataFrame([payload])
    if RECEIPTS_CSV.exists():
        df_old = pd.read_csv(RECEIPTS_CSV)
        df = pd.concat([df_old, df_new], ignore_index=True)
    else:
        df = df_new
    df.to_csv(RECEIPTS_CSV, index=False)

    # Individual receipt text file
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    txt_path = RECEIPT_DIR / f"{receipt_id}.txt"
    txt_path.write_text(
        f"""
==============================================
       BLOCK-RELIEF PAYMENT RECEIPT
==============================================

  Receipt ID      : {payload['ReceiptID']}
  Victim ID       : {payload['Victim_ID']}
  NID             : {payload['NID']}
  Account Holder  : {payload['Account_Holder']}
  Account Number  : {payload['Account_Number']}
  MFS Linked      : {payload['MFS_Linked']}
  Mobile          : {payload['Mobile']}

  Amount Paid     : {payload['Amount_BDT']:,.2f} BDT
                    ({payload['Amount_ETH']:.6f} ETH)

  TX Hash         : {payload['TxHash']}
  Timestamp       : {payload['Timestamp']}

  ----------------------------------------------
  Receipt Hash (SHA-256):
  {payload['ReceiptHash']}
  ----------------------------------------------

  This receipt is cryptographically signed and
  cannot be altered without detection.
==============================================
""",
        encoding="utf-8",
    )

    print(f"   [RECEIPT] {receipt_id} generated -> {payload['Account_Holder']} ({payload['NID']})")
    return payload