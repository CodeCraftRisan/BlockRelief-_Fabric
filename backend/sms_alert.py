"""
============================================================
  Block-Relief : SMS Alert (self-contained)
============================================================
  Phase 1.1 / C6 — original Ganache `Backend.sms_alert` logic
  copy. On-chain payment confirm-er por victim-ke Bengali
  relief confirmation SMS (simulation log + optional free
  email-to-SMS). No external Ganache dependency.
============================================================
"""

from datetime import datetime

import pandas as pd

from fabric_config import SMS_LOG_CSV


def _log_sms(mobile: str, message: str, status: str, response: str = ""):
    """Append a row to sms_log_fabric.csv (short, safe)."""
    try:
        if not SMS_LOG_CSV.exists():
            SMS_LOG_CSV.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(columns=["Timestamp", "Mobile", "Message", "Status", "Response"]).to_csv(
                SMS_LOG_CSV, index=False)
        df = pd.read_csv(SMS_LOG_CSV)
        row = {
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Mobile": mobile,
            "Message": message,
            "Status": status,
            "Response": response,
        }
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
        df.to_csv(SMS_LOG_CSV, index=False)
    except Exception as e:
        print(f"   [SMS-LOG] error: {e}")


def send_relief_confirmation(mobile: str, receipt: dict) -> bool:
    """Victim-ke Bengali confirmation SMS (simulated)."""
    msg = (
        "Block-Relief\n"
        "priyo subhobhogi,\n"
        "apanar tran tohbole nishchito hoyeche.\n"
        f"poriman: {receipt['Amount_BDT']:,.0f} BDT\n"
        f"Receipt: {receipt['ReceiptID']}\n"
        f"tarikh: {str(receipt['Timestamp'])[:10]}"
    )
    _log_sms(mobile, msg, "SIMULATED_SUCCESS")
    print(f"   [SMS] relief confirmation -> {mobile}")
    return True