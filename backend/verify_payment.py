import sys
from pathlib import Path
import pandas as pd

_BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fabric_stats

if __name__ == "__main__":
    # V-scheme (C6): victims are V001..V420 — numeric "1" is the old ID scheme.
    vid = sys.argv[1] if len(sys.argv) > 1 else "V001"
    v = fabric_stats.get_victim(vid)
    print(f"=== Victim {vid} ===")
    print("paid =", v.get("paid"))
    print("reliefAmountBDT =", v.get("reliefAmountBDT"))
    print("paymentReference =", v.get("paymentReference"))
    print("receiptHash =", v.get("receiptHash"))

    recs = pd.read_csv(_BASE / "data" / "receipts_fabric.csv")
    recs["ReceiptID"] = recs["ReceiptID"].astype(str)
    row = recs[recs["ReceiptID"] == v["paymentReference"]].iloc[0]
    print("CSV hash =", row["ReceiptHash"])
    print("MATCH =", v["receiptHash"] == row["ReceiptHash"])

    victims = fabric_stats.get_all_victims()
    paid = sum(1 for x in victims if x.get("paid"))
    print("Paid on-chain:", paid, "/", len(victims))
