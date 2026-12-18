"""
============================================================
  Block-Relief : Fabric Config (self-contained)
============================================================
  Phase 1.1 / C6 — original Ganache `Backend.config` dependency
  remove korar jonno ei self-contained module. Only paths +
  normalize_phone (logic original project-er sathe same).
============================================================
"""

from pathlib import Path

FABRIC_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RECEIPTS_CSV = FABRIC_DATA_DIR / "receipts_fabric.csv"
RECEIPT_DIR = FABRIC_DATA_DIR / "receipts_fabric"
SMS_LOG_CSV = FABRIC_DATA_DIR / "sms_log_fabric.csv"
BANK_ACCOUNTS_CSV = FABRIC_DATA_DIR / "bank_accounts_fabric.csv"

ALLOCATION_CSV = FABRIC_DATA_DIR / "blockchain_registration_input.csv"


def normalize_phone(raw) -> str:
    """Normalize a raw phone string to +880... BD format.

    Same logic as the original Ganache project's config.normalize_phone.
    """
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s or s.lower() == "nan":
        return ""
    if s.endswith(".0"):
        s = s[:-2]
    digits = "".join(ch for ch in s if ch.isdigit())
    if not digits:
        return ""
    if digits.startswith("880"):
        return "+" + digits
    if digits.startswith("0"):
        return "+88" + digits
    return "+880" + digits