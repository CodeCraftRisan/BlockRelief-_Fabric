"""
============================================================
  Block-Relief v2 : Enhanced Fabric Flask API

  NEW FEATURES:
  - Multi-region support
  - Multi-org payment approval workflow
  - ML fraud detection integration
  - Ethereum bridge integration
  - SMS gateway (simulation mode)
============================================================
"""

import hashlib
import json
import os
import random
import re as _re
import secrets
import ssl
import sys
import threading
import time as _time
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request
from flask_cors import CORS

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

_BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(_BASE_DIR))
import fabric_stats
from fraud_detector import check_victim_fraud
from fuzzy_vulnerability import (CRITERIA, CRITERION_LABELS, WEIGHTS,
                                 calculate_score, classify, methodology)
from sms_gateway import send_donation_otp as _send_donation_otp_sim, send_payment_confirmation as _send_payment_confirmation_sim, send_donation_receipt as _send_donation_receipt_sim
from sms_gateway_free import send_sms_via_email, detect_operator, OPERATOR_GATEWAYS
from volunteer_sync import VolunteerCsvSynchronizer

# Optional: Ethereum bridge (will work if configured)
try:
    from bridge.fabric_to_eth import anchor_donation_to_ethereum
    ETHEREUM_BRIDGE_AVAILABLE = True
except:
    ETHEREUM_BRIDGE_AVAILABLE = False
    _log = "Ethereum bridge not available (bridge/fabric_to_eth.py not found)"
    try:
        print(_log)
    except UnicodeEncodeError:
        print(_log.encode("ascii", "replace").decode("ascii"))

FABRIC_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DONATIONS_CSV = FABRIC_DATA_DIR / "donations_fabric.csv"
SMS_LOG_CSV = FABRIC_DATA_DIR / "sms_log_fabric.csv"
DONOR_ACCOUNTS_CSV = FABRIC_DATA_DIR / "donor_accounts.csv"
DONOR_TRANSACTIONS_CSV = FABRIC_DATA_DIR / "donor_transactions.csv"

PAYMENT_METHODS = {
    "bkash": {"label": "bKash Simulation", "code": 1},
    "nagad": {"label": "Nagad Simulation", "code": 2},
    "rocket": {"label": "Rocket Simulation", "code": 3},
    "bank_card": {"label": "Bank/Card Simulation", "code": 4},
}

# Location metadata is deliberately separate from the changing disaster state.
# Fabric remains the source of truth for which relief regions exist; this file
# supplies the coordinates needed by mapping/weather services. Admin-created
# regions are validated and added to it through /api/region/<id>/initialize.
REGION_LOCATIONS_FILE = FABRIC_DATA_DIR / "region_locations.json"
_REGION_FILE_LOCK = threading.Lock()
_DONOR_ACCOUNT_LOCK = threading.Lock()
_DONATION_LOCK = threading.Lock()


def _normalise_region_id(value: str) -> str:
    region_id = _re.sub(r"[^A-Z0-9_-]", "", str(value or "").strip().upper())
    if not region_id or len(region_id) > 40:
        raise ValueError("region ID must contain 1-40 letters, numbers, '-' or '_'")
    return region_id


def _load_region_locations() -> dict:
    try:
        with REGION_LOCATIONS_FILE.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return {str(k).upper(): v for k, v in data.items() if isinstance(v, dict)}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def _save_region_location(region_id: str, metadata: dict) -> None:
    """Persist a canonical location using an atomic replace."""
    with _REGION_FILE_LOCK:
        locations = _load_region_locations()
        locations[region_id] = metadata
        temporary = REGION_LOCATIONS_FILE.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(locations, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        temporary.replace(REGION_LOCATIONS_FILE)


def _location_for(region_id: str) -> dict:
    return _load_region_locations().get(str(region_id).upper(), {})


def _enrich_region(region: dict) -> dict:
    location = _location_for(region.get("regionID", ""))
    if location:
        region.update({key: value for key, value in location.items()
                       if key not in region or region[key] in (None, "")})
    return region


_VULNERABILITY_CACHE: dict = {"mtime": None, "regions": {}}


def _vulnerability_region_stats() -> dict:
    """Aggregate the reproducible Fuzzy-AHP registration dataset by region."""
    source = FABRIC_DATA_DIR / "blockchain_registration_input.csv"
    if not source.exists():
        return {}
    mtime = source.stat().st_mtime
    if _VULNERABILITY_CACHE.get("mtime") == mtime:
        return _VULNERABILITY_CACHE["regions"]

    import pandas as pd
    df = pd.read_csv(source)
    required = {"RegionID", "Vulnerability_Score", "Water_Depth_M",
                "House_Damage_Pct", "Household_Size", "Monthly_Income_BDT",
                "Vulnerable_Members"}
    if not required.issubset(df.columns):
        return {}
    column_to_criterion = {
        "Water_Depth_M": "flood_exposure",
        "House_Damage_Pct": "house_damage",
        "Vulnerable_Members": "vulnerable_members",
        "Monthly_Income_BDT": "income_poverty",
        "Household_Size": "household_size",
    }
    raw_labels = {
        "Water_Depth_M": "Water depth (m)",
        "House_Damage_Pct": "House damage (%)",
        "Vulnerable_Members": "Vulnerable members",
        "Monthly_Income_BDT": "Monthly income (BDT)",
        "Household_Size": "Household size",
    }
    result = {}
    for region_id, group in df.groupby(df["RegionID"].astype(str).str.upper()):
        memberships_by_criterion = {key: [] for key in CRITERIA}
        for _, row in group.iterrows():
            _, fuzzy = calculate_score({
                "water_depth_m": row["Water_Depth_M"],
                "house_damage_pct": row["House_Damage_Pct"],
                "household_size": row["Household_Size"],
                "monthly_income_bdt": row["Monthly_Income_BDT"],
                "vulnerable_members": row["Vulnerable_Members"],
            })
            for key in CRITERIA:
                memberships_by_criterion[key].append(fuzzy[key])
        scores = group["Vulnerability_Score"].astype(float)
        class_counts = {name: 0 for name in ("LOW", "MODERATE", "HIGH", "CRITICAL")}
        for score in scores:
            class_counts[classify(float(score))] += 1
        factor_details = []
        for column, criterion in column_to_criterion.items():
            avg_membership = sum(memberships_by_criterion[criterion]) / len(group)
            factor_details.append({
                "criterion": criterion,
                "label": CRITERION_LABELS[criterion],
                "rawLabel": raw_labels[column],
                "rawAverage": round(float(group[column].mean()), 2),
                "weight": round(WEIGHTS[criterion], 4),
                "membership": round(avg_membership, 4),
                "contribution": round(WEIGHTS[criterion] * avg_membership, 4),
            })
        factor_details.sort(key=lambda item: item["contribution"], reverse=True)
        allocated = float(group.get("Allocated_Fund_BDT", pd.Series(dtype=float)).sum())
        result[region_id] = {
            "method": "Fuzzy AHP",
            "source": "data/blockchain_registration_input.csv",
            "averageScore": round(float(scores.mean()), 4),
            "medianScore": round(float(scores.median()), 4),
            "maximumScore": round(float(scores.max()), 4),
            "class": classify(float(scores.mean())),
            "classCounts": class_counts,
            "beneficiaryCount": int(len(group)),
            "factors": factor_details,
            "allocatedFundBDT": round(allocated, 2),
        }
    _VULNERABILITY_CACHE.update({"mtime": mtime, "regions": result})
    return result

app = Flask(__name__, static_folder=str(_BASE_DIR / "frontend"), static_url_path="")
CORS(app, origins=[
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:5000",
    "http://localhost:5000",
    "http://127.0.0.1:5001",
    "http://localhost:5001",
    "null",
])

_VOLUNTEER_SYNC = VolunteerCsvSynchronizer()
_VOLUNTEER_SYNC_INTERVAL = max(5, int(os.getenv("BLOCKRELIEF_VOLUNTEER_SYNC_SECONDS", "15")))

# Serve the main dashboard at the root so the whole project runs on one port.
@app.route("/")
def index_root():
    return app.send_static_file("index_fabric.html")

# ---------------- Security stores ----------------
_otp_store: dict = {}
_OTP_TTL_SECONDS = 300
_OTP_MAX_ATTEMPTS = 3
_ADMIN_USERNAME = os.getenv("BLOCKRELIEF_ADMIN_USERNAME", "admin")
_ADMIN_PASSWORD = os.getenv("BLOCKRELIEF_ADMIN_PASSWORD", "blockrelief2026")
if os.getenv("BLOCKRELIEF_ADMIN_PASSWORD", "") == "":
    print("⚠️  BLOCKRELIEF_ADMIN_PASSWORD not set — using DEFAULT demo password. "
          "Set it before any non-local deployment.")
_ADMIN_TOKENS: dict = {}

# OTP leak containment (s10): the generated OTP used to be returned in the
# HTTP response, which defeats out-of-band verification entirely. In real
# delivery mode the OTP now goes ONLY to the SMS/email channel. The response
# field stays available for offline demos via BLOCKRELIEF_DEMO_MODE=1.
_DEMO_MODE = os.getenv("BLOCKRELIEF_DEMO_MODE", "0") == "1"

# ---- Simple in-memory rate limiter (fixed-window per key) ----
# Login + OTP endpoints are the two brute-force/abuse surfaces.
_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMITS: dict = {}  # (bucket, key) -> [window_start_epoch, count]

def _rate_limit(bucket: str, key: str, max_requests: int, window_seconds: int):
    """Return True if allowed, False if the limit is exceeded."""
    now = _time.time()
    with _RATE_LIMIT_LOCK:
        entry = _RATE_LIMITS.get((bucket, key))
        if entry is None or now - entry[0] >= window_seconds:
            _RATE_LIMITS[(bucket, key)] = [now, 1]
            return True
        entry[1] += 1
        return entry[1] <= max_requests

def _client_ip() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()

def _parse_org(value, default: int = 1) -> int:
    """Accept an org as int, numeric string ('1') or label ('Org2', 'org3MSP').
    Returns the org number, or -1 when unparseable/invalid (validated at the
    endpoint with a 400 instead of an uncaught int() ValueError → 500)."""
    if value is None or value == "" or isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        org = int(value)
        return org if org in (1, 2, 3) else -1
    s = str(value).strip()
    if s.isdigit():
        org = int(s)
        return org if org in (1, 2, 3) else -1
    m = _re.search(r"org\s*[-_ ]?(\d)", s, _re.IGNORECASE)
    if m:
        org = int(m.group(1))
        return org if org in (1, 2, 3) else -1
    return -1

# ---------------- PII masking helpers (s10) ----------------
def _mask_name(name: str) -> str:
    """Mask a person name for public endpoints: keep first letter of each
    word, star out the rest ('Momena Haldar' -> 'M***** H*****')."""
    words = str(name or "").strip().split()
    if not words:
        return ""
    out = []
    for w in words:
        out.append((w[0] + "*" * max(len(w) - 1, 0)) if len(w) > 1 else w)
    return " ".join(out)

def _public_victims(victims: list) -> list:
    """Copy victim records for PUBLIC consumption: mask names, drop NID-like
    fields, keep everything the dashboard genuinely needs."""
    safe = []
    for v in victims:
        v = dict(v)
        if v.get("name"):
            v["name"] = _mask_name(v["name"])
        for k in ("nid", "NID", "phone", "bankAccount"):
            v.pop(k, None)
        safe.append(v)
    return safe

def _require_admin(request):
    """Validate admin authentication"""
    auth = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "", 1).strip() if auth.startswith("Bearer") else ""
    if not token or token not in _ADMIN_TOKENS:
        return False
    if _ADMIN_TOKENS[token] < datetime.now().timestamp():
        _ADMIN_TOKENS.pop(token, None)
        return False
    return True

# ---------------- Helpers ----------------
def _q(func: str, *args, **kwargs) -> tuple[bool, str]:
    """Call fabric_stats.query and return (success, json_string)."""
    result = fabric_stats.query(func, *args, **kwargs)
    if isinstance(result, dict) and "error" in result:
        return False, json.dumps(result)
    return True, json.dumps(result)

def _mask_mobile(raw: str) -> str:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if not digits:
        return ""
    if digits.startswith("880"):
        local = "0" + digits[3:]
    elif digits.startswith("0"):
        local = digits
    else:
        local = "0" + digits[-10:]
    if len(local) < 7:
        return local
    return f"{local[:3]}****{local[-4:]}"

def _next_donation_id(df) -> tuple[str, str]:
    year = datetime.now().year
    prefix = f"BRD-{year}-"
    last_num = 0
    if not df.empty and "Donation_ID" in df.columns:
        for value in df["Donation_ID"].astype(str):
            if value.startswith(prefix):
                try:
                    last_num = max(last_num, int(value.split("-")[-1]))
                except Exception:
                    pass
    # Wallet reservations are persisted before the Fabric invoke. Include them
    # so concurrent requests cannot reuse an ID that is still pending.
    try:
        pending = _load_donor_transactions()
        if not pending.empty and "Donation_ID" in pending.columns:
            for value in pending["Donation_ID"].astype(str):
                if value.startswith(prefix):
                    try:
                        last_num = max(last_num, int(value.split("-")[-1]))
                    except Exception:
                        pass
    except Exception:
        pass
    serial = last_num + 1
    return f"{prefix}{serial:04d}", f"ANON-{serial:04d}"

def _load_donations():
    import pandas as pd
    if DONATIONS_CSV.exists():
        return pd.read_csv(DONATIONS_CSV)
    return pd.DataFrame()

def _atomic_write_csv(df, destination: Path) -> None:
    """Write a CSV through an atomic replace so readers never see a partial file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    df.to_csv(temporary, index=False)
    temporary.replace(destination)

def _load_donor_accounts():
    import pandas as pd
    if not DONOR_ACCOUNTS_CSV.exists():
        return pd.DataFrame()
    return pd.read_csv(DONOR_ACCOUNTS_CSV, dtype={
        "Donor_ID": str, "Mobile": str, "Platform_ID": str,
        "Account_Number": str,
    })

def _load_donor_transactions():
    import pandas as pd
    if not DONOR_TRANSACTIONS_CSV.exists():
        return pd.DataFrame()
    return pd.read_csv(DONOR_TRANSACTIONS_CSV, dtype=str)

def _mask_account_number(value: str) -> str:
    text = str(value or "").strip()
    if len(text) <= 4:
        return text
    return f"{text[:3]}{'*' * max(4, len(text) - 7)}{text[-4:]}"

def _find_donor_account(accounts, donor_id: str, method_id: str):
    if accounts.empty:
        raise ValueError("Donor account dataset is unavailable")
    matches = accounts[
        (accounts["Donor_ID"].astype(str).str.upper() == donor_id.upper()) &
        (accounts["Platform_ID"].astype(str).str.lower() == method_id.lower()) &
        (accounts["Status"].astype(str).str.upper() == "ACTIVE")
    ]
    if matches.empty:
        raise ValueError("This donor does not have an active account for that payment method")
    return int(matches.index[0]), matches.iloc[0]

def _reserve_donor_balance(donor_id: str, method_id: str, amount_bdt: float,
                           donation_id: str, region_id: str) -> dict:
    """Atomically reserve a simulated wallet balance before the Fabric invoke."""
    import pandas as pd
    with _DONOR_ACCOUNT_LOCK:
        accounts = _load_donor_accounts()
        index, account = _find_donor_account(accounts, donor_id, method_id)
        before = round(float(account["Current_Balance_BDT"]), 2)
        amount_bdt = round(float(amount_bdt), 2)
        if before < amount_bdt:
            raise ValueError(
                f"Insufficient balance. Available ৳{before:,.2f}; requested ৳{amount_bdt:,.2f}"
            )
        after = round(before - amount_bdt, 2)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        accounts.at[index, "Current_Balance_BDT"] = after
        accounts.at[index, "Last_Updated"] = now
        _atomic_write_csv(accounts, DONOR_ACCOUNTS_CSV)

        transaction_id = f"WAL-{donation_id}"
        transaction = {
            "Transaction_ID": transaction_id,
            "Donation_ID": donation_id,
            "Donor_ID": donor_id,
            "Platform_ID": method_id,
            "Account_Number": str(account["Account_Number"]),
            "Amount_BDT": amount_bdt,
            "Balance_Before_BDT": before,
            "Balance_After_BDT": after,
            "RegionID": region_id or "GENERAL",
            "Status": "PENDING",
            "Created_At": now,
            "Fabric_Tx": "",
        }
        transactions = _load_donor_transactions()
        transactions = (pd.DataFrame([transaction]) if transactions.empty else
                        pd.concat([transactions, pd.DataFrame([transaction])], ignore_index=True))
        _atomic_write_csv(transactions, DONOR_TRANSACTIONS_CSV)
        return {**transaction, "Donor_Name": str(account["Donor_Name"]),
                "Mobile": str(account["Mobile"])}

def _settle_donor_balance(reservation: dict, success: bool, fabric_tx: str = "") -> None:
    """Confirm a wallet reservation, or restore the balance after Fabric failure."""
    with _DONOR_ACCOUNT_LOCK:
        transactions = _load_donor_transactions()
        if not transactions.empty:
            match = transactions["Transaction_ID"].astype(str) == reservation["Transaction_ID"]
            transactions.loc[match, "Status"] = "CONFIRMED" if success else "REVERSED"
            transactions.loc[match, "Fabric_Tx"] = str(fabric_tx or "")
            _atomic_write_csv(transactions, DONOR_TRANSACTIONS_CSV)
        if success:
            return
        accounts = _load_donor_accounts()
        index, _ = _find_donor_account(accounts, reservation["Donor_ID"], reservation["Platform_ID"])
        accounts.at[index, "Current_Balance_BDT"] = round(float(reservation["Balance_Before_BDT"]), 2)
        accounts.at[index, "Last_Updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _atomic_write_csv(accounts, DONOR_ACCOUNTS_CSV)

# ============================================================
#  SMS GATEWAY (FREE Email-to-SMS + Simulation fallback)
# ============================================================

def _send_sms_free(mobile, message):
    """Send SMS via FREE email-to-SMS gateway (Gmail SMTP). Falls back to simulation."""
    try:
        clean_mobile = str(mobile).replace('+88', '').replace('88', '').replace(' ', '').replace('-', '')
        result = send_sms_via_email(clean_mobile, message)
        if result:
            return {"status": "SENT_SMS", "mode": "EMAIL_SMS", "delivered": True}
    except Exception as e:
        print(f"⚠️  Free SMS failed, falling back to simulation: {e}")

    # Fallback: simulation log
    sim_result = _send_donation_otp_sim(mobile, message.split(':')[-1].split('\n')[0].strip() if 'OTP' in message else "MSG")
    return {"status": "SIMULATED", "mode": "CSV_LOG", "delivered": False, "simulated": True}


def _purge_expired_otps() -> None:
    """Remove expired OTP entries so the in-memory store cannot grow
    unboundedly (any expired entry is dead weight — it can never verify)."""
    now = datetime.now().timestamp()
    expired = [k for k, v in _otp_store.items() if v.get("expires_at", 0) < now]
    for k in expired:
        _otp_store.pop(k, None)


def send_donation_otp_free(mobile, otp):
    message = f"BlockRelief OTP: {otp}\nValid for 5 minutes.\nDo not share this code."
    return _send_sms_free(mobile, message)


def send_email_otp(recipient_email, otp):
    """Send an OTP through Gmail SMTP without exposing it to the browser."""
    sender_email = os.getenv("SMS_SENDER_EMAIL", "").strip()
    # Google sometimes displays app passwords grouped with spaces. SMTP expects
    # the same 16 characters without those presentation spaces.
    sender_password = os.getenv("SMS_SENDER_PASSWORD", "").replace(" ", "")
    if not sender_email or not sender_password:
        return {
            "status": "EMAIL_NOT_CONFIGURED",
            "delivered": False,
            "reason": "Gmail sender or Google App Password is missing",
        }
    try:
        import smtplib
        from email.mime.text import MIMEText

        msg = MIMEText(f"Your BlockRelief OTP: {otp}\nValid for 5 minutes.\nDo not share this code.", 'plain')
        msg['From'] = sender_email
        msg['Subject'] = 'BlockRelief OTP Verification'
        msg['To'] = recipient_email

        with smtplib.SMTP('smtp.gmail.com', 587, timeout=15) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.login(sender_email, sender_password)
            server.sendmail(sender_email, recipient_email, msg.as_string())
        return {"status": "SENT_EMAIL", "mode": "EMAIL", "delivered": True}
    except Exception as exc:
        # Do not return SMTP responses or credentials to the browser. The error
        # class is sufficient to distinguish authentication/network failures.
        print(f"OTP email delivery failed: {type(exc).__name__}", file=sys.stderr)
        return {
            "status": "EMAIL_FAILED",
            "delivered": False,
            "reason": "Gmail authentication or SMTP connection failed",
        }


def send_payment_confirmation_free(mobile, victim_name, amount_bdt, receipt_id, region_name):
    message = (
        f"সুসংবাদ! {victim_name}\n"
        f"আপনার ত্রাণ {amount_bdt:,.0f} টাকা আপনার account-এ credit হয়েছে।\n"
        f"Region: {region_name}\n"
        f"Receipt: {receipt_id}\n"
        f"- BlockRelief Bangladesh"
    )
    return _send_sms_free(mobile, message)


def send_donation_receipt_free(mobile, donor_name, amount_bdt, region_name, donation_id):
    message = (
        f"ধন্যবাদ {donor_name}!\n"
        f"আপনার দান {amount_bdt:,.0f} টাকা {region_name} region-এ সফলভাবে গৃহীত হয়েছে।\n"
        f"Donation ID: {donation_id}\n"
        f"Blockchain-এ সংরক্ষিত।"
    )
    return _send_sms_free(mobile, message)


# ============================================================
#  REGION ENDPOINTS (NEW)
# ============================================================

@app.route("/api/location-catalog")
def location_catalog():
    """Canonical locations available for region creation and form pickers."""
    locations = _load_region_locations()
    return jsonify([{"regionID": region_id, **metadata}
                    for region_id, metadata in sorted(locations.items())])


@app.route("/api/volunteer-sync/status")
def volunteer_sync_status():
    """Report auditable CSV ingestion counts without exposing beneficiary PII."""
    return jsonify(_VOLUNTEER_SYNC.status())


@app.route("/api/volunteer-sync", methods=["POST"])
def volunteer_sync_now():
    """Admin-triggered immediate sync; the background watcher uses the same path."""
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    result = _VOLUNTEER_SYNC.sync_once()
    if result.get("synced"):
        _VULNERABILITY_CACHE.update({"mtime": None, "regions": {}})
        _SEVERITY_CACHE.update({"data": None, "ts": 0.0})
    return jsonify({"success": result.get("failed", 0) == 0, **result})

@app.route("/api/regions")
def get_regions():
    """Get all regions with live statistics"""
    try:
        success, data = _q("GetAllRegions")
        if not success:
            return jsonify({"error": data}), 500

        regions = json.loads(data)

        for region in regions:
            _enrich_region(region)

        return jsonify(regions)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/campaigns")
def campaigns_public():
    """Build public fundraising campaigns from Fabric plus its gateway audit.

    A relief region is the campaign aggregate. Donations remain append-only
    ledger events, and a campaign automatically moves to the historical list
    once its region distribution is finalized.
    """
    try:
        regions = fabric_stats.get_all_regions()
        donations = fabric_stats.get_all_donations()
        # Keep campaigns available while the local Fabric network is starting
        # or temporarily offline. The reproducible registration dataset owns
        # the same region IDs and beneficiary counts; confirmed donations are
        # still reconciled below from the append-only gateway audit.
        vulnerability_regions = _vulnerability_region_stats()
        live_region_ids = {
            str(region.get("regionID", "")).strip().upper()
            for region in regions
        }
        for region_id, stats in vulnerability_regions.items():
            if region_id in live_region_ids:
                continue
            metadata = _location_for(region_id)
            allocated = float(stats.get("allocatedFundBDT", 0) or 0)
            regions.append({
                "regionID": region_id,
                "regionName": metadata.get("nameEnglish", region_id.title()),
                # Registration allocations are generated at 90% of the
                # campaign target in the demo dataset.
                "targetFundBDT": round(allocated / 0.9, 2) if allocated else 0,
                "totalDonatedBDT": 0,
                "victimCount": int(stats.get("beneficiaryCount", 0) or 0),
                "reservePoolBDT": 0,
                "distributed": False,
                "campaignFallback": True,
            })
        # Multi-channel development networks can temporarily expose regions on
        # one channel and donation records on another. Every successful gateway
        # donation is also written to donations_fabric.csv after Fabric accepts
        # it. Reconcile that confirmed audit record by donation ID so the public
        # campaign does not incorrectly remain at zero while channels converge.
        by_id = {
            str(item.get("donationID", "")).strip(): dict(item)
            for item in donations
            if str(item.get("donationID", "")).strip()
        }
        audit = _load_donations()
        if not audit.empty:
            for _, row in audit.iterrows():
                donation_id = str(row.get("Donation_ID", "")).strip()
                region_id = str(row.get("RegionID", "")).strip().upper()
                status = str(row.get("Status", "")).strip().upper()
                if (not donation_id or donation_id in by_id or status != "CONFIRMED"
                        or region_id in ("", "GENERAL", "NAN")):
                    continue
                by_id[donation_id] = {
                    "donationID": donation_id,
                    "regionID": region_id,
                    "amountBDT": float(row.get("Amount_BDT", 0) or 0),
                    "donatedAt": str(row.get("Timestamp", "")),
                    "source": "confirmed-fabric-gateway-audit",
                }
        donations = list(by_id.values())
        by_region: dict[str, list[dict]] = {}
        unassigned_total = 0.0
        for donation in donations:
            region_id = str(donation.get("regionID", "")).strip().upper()
            if not region_id:
                unassigned_total += float(donation.get("amountBDT", 0) or 0)
                continue
            by_region.setdefault(region_id, []).append(donation)

        campaigns = []
        for region in regions:
            region_id = str(region.get("regionID", "")).upper()
            target = float(region.get("targetFundBDT", 0) or 0)
            ledger_events = sorted(
                by_region.get(region_id, []),
                key=lambda item: str(item.get("donatedAt", "")),
            )
            event_total = sum(float(item.get("amountBDT", 0) or 0)
                              for item in ledger_events)
            collected = max(float(region.get("totalDonatedBDT", 0) or 0), event_total)
            distributed = bool(region.get("distributed", False))
            if distributed:
                status, label = "COMPLETED", "Relief distributed"
            elif target > 0 and collected >= target:
                status, label = "FUNDED", "Target reached"
            else:
                status, label = "ACTIVE", "Accepting donations"

            metadata = _location_for(region_id)
            campaigns.append({
                "campaignID": f"CMP-{region_id}",
                "regionID": region_id,
                "title": f"{region.get('regionName', region_id)} Flood Relief Campaign",
                "regionName": region.get("regionName", region_id),
                "nameBangla": metadata.get("nameBangla", ""),
                "district": metadata.get("district", ""),
                "division": metadata.get("division", ""),
                "status": status,
                "statusLabel": label,
                "acceptingDonations": status == "ACTIVE",
                "targetFundBDT": round(target, 2),
                "collectedBDT": round(collected, 2),
                "remainingBDT": round(max(0, target - collected), 2),
                "progressPct": round(min(100, collected / target * 100), 2) if target else 0,
                "beneficiaryCount": int(region.get("victimCount", 0) or 0),
                "reservePoolBDT": float(region.get("reservePoolBDT", 0) or 0),
                "donationCount": len(ledger_events),
                "startedAt": ledger_events[0].get("donatedAt") if ledger_events else None,
                "latestDonationAt": ledger_events[-1].get("donatedAt") if ledger_events else None,
                "events": [{
                    "type": "DONATION_RECORDED",
                    "donationID": event.get("donationID", ""),
                    "amountBDT": float(event.get("amountBDT", 0) or 0),
                    "occurredAt": event.get("donatedAt"),
                } for event in reversed(ledger_events[-5:])],
                "source": ("confirmed-audit-with-registration-fallback"
                           if region.get("campaignFallback") else "hyperledger-fabric"),
            })

        active = sorted(
            (item for item in campaigns if item["status"] != "COMPLETED"),
            key=lambda item: (item["status"] != "ACTIVE", -item["progressPct"], item["regionName"]),
        )
        previous = sorted(
            (item for item in campaigns if item["status"] == "COMPLETED"),
            key=lambda item: item.get("latestDonationAt") or "", reverse=True,
        )
        return jsonify({
            "updatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": "hyperledger-fabric",
            "active": active,
            "previous": previous,
            "summary": {
                "activeCampaigns": len(active),
                "completedCampaigns": len(previous),
                "onChainCampaignDonationsBDT": round(sum(
                    item["collectedBDT"] for item in campaigns), 2),
                "unassignedDonationsBDT": round(unassigned_total, 2),
            },
        })
    except Exception as exc:
        return jsonify({"error": str(exc), "active": [], "previous": []}), 500

@app.route("/api/region/<region_id>")
def get_region(region_id):
    """Get single region details"""
    try:
        success, data = _q("GetRegion", region_id)
        if not success:
            return jsonify({"error": data}), 404

        region = json.loads(data)

        _enrich_region(region)

        return jsonify(region)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/region/<region_id>/victims")
def get_region_victims(region_id):
    """Get all victims in a specific region"""
    try:
        success, data = _q("GetRegionVictims", region_id)
        if not success:
            return jsonify({"error": data}), 500

        victims = json.loads(data)

        # Shorten identity hash for privacy
        for v in victims:
            if v.get("identityHash"):
                v["identityHash"] = v["identityHash"][:18] + "..."

        return jsonify(_public_victims(victims))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/region/<region_id>/donations")
def get_region_donations(region_id):
    """Get all donations for a specific region"""
    try:
        success, data = _q("GetRegionDonations", region_id)
        if not success:
            return jsonify({"error": data}), 500

        donations = json.loads(data)
        return jsonify(donations)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/region/<region_id>/stats")
def get_region_stats(region_id):
    """Get summary statistics for a specific region"""
    try:
        region_success, region_data = _q("GetRegion", region_id)
        if not region_success:
            return jsonify({"error": region_data}), 404

        region = json.loads(region_data)
        victims_success, victims_data = _q("GetRegionVictims", region_id)
        victims = json.loads(victims_data) if victims_success else []

        donated = region.get("totalDonatedBDT", 0)
        target = region.get("targetFundBDT", 0)
        victim_count = region.get("victimCount", len(victims))

        distributed = region.get("distributed", False)
        reserve_pool = region.get("reservePoolBDT", 0)

        total_allocated = sum(float(v.get("allocatedAmountBDT", 0)) for v in victims)
        paid_count = sum(1 for v in victims if v.get("paid"))

        stats = {
            "regionID": region_id,
            "regionName": region.get("regionName", region_id),
            "victimCount": victim_count,
            "paidCount": paid_count,
            "totalAllocatedBDT": total_allocated,
            "totalDonatedBDT": donated,
            "targetFundBDT": target,
            "reservePoolBDT": reserve_pool,
            "distributed": distributed,
            "fundProgressPct": (donated / target * 100) if target else 0,
        }

        _enrich_region(stats)

        return jsonify(stats)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/region/<region_id>/initialize", methods=["POST"])
def region_initialize(region_id):
    """Create a validated, location-aware region on the ledger.

    Known districts can omit coordinates when they already exist in the local
    catalogue. Otherwise exact coordinates are required and must fall inside
    Bangladesh's bounding box. This prevents spelling variants from silently
    becoming separate map locations.
    """
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        region_id = _normalise_region_id(region_id)
        existing_location = _location_for(region_id)
        region_name = str(payload.get("region_name") or
                          existing_location.get("nameEnglish") or region_id).strip()
        district = str(payload.get("district") or
                       existing_location.get("district") or region_name).strip()
        division = str(payload.get("division") or
                       existing_location.get("division") or "").strip()
        latitude = payload.get("latitude")
        longitude = payload.get("longitude")
        if latitude in (None, ""):
            latitude = existing_location.get("latitude")
        if longitude in (None, ""):
            longitude = existing_location.get("longitude")
        if latitude is None or longitude is None:
            return jsonify({"success": False, "error":
                            "A known district or latitude/longitude is required"}), 400
        latitude, longitude = float(latitude), float(longitude)
        if not (20.5 <= latitude <= 26.7 and 88.0 <= longitude <= 92.8):
            return jsonify({"success": False, "error":
                            "Coordinates must be inside Bangladesh"}), 400
        target = float(payload.get("target_fund_bdt", 0))
        if target <= 0:
            return jsonify({"success": False, "error": "target_fund_bdt must be > 0"}), 400
        ok, detail = fabric_stats.initialize_region(region_id, region_name, target)
        if ok:
            _save_region_location(region_id, {
                "district": district,
                "division": division,
                "latitude": latitude,
                "longitude": longitude,
                "nameBangla": str(payload.get("name_bangla") or
                                   existing_location.get("nameBangla") or "").strip(),
                "nameEnglish": region_name,
            })
            _SEVERITY_CACHE.update({"data": None, "ts": 0.0})
        return jsonify({"success": ok, "detail": detail,
                        "regionID": region_id, "targetFundBDT": target,
                        "latitude": latitude, "longitude": longitude})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

@app.route("/api/region/<region_id>/donate", methods=["POST"])
def region_donate(region_id):
    """Donate to a specific region."""
    try:
        payload = request.get_json(force=True, silent=True) or {}
        amount_bdt = float(payload.get("amount_bdt", 0))
        if amount_bdt <= 0:
            return jsonify({"success": False, "error": "amount_bdt must be > 0"}), 400
        ok, detail = fabric_stats.donate_to_region(region_id, amount_bdt)
        return jsonify({"success": ok, "detail": detail,
                        "regionID": region_id, "amountBDT": amount_bdt})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

@app.route("/api/region/<region_id>/distribute", methods=["POST"])
def distribute_region(region_id):
    """Finalize distribution for a specific region (admin only)"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        success, detail = fabric_stats.invoke("FinalizeRegionDistribution", region_id)
        if not success:
            return jsonify({"success": False, "error": detail}), 500
        return jsonify({"success": True, "message": f"Distribution finalized for {region_id}"})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ============================================================
#  MULTI-SIG PAYMENT APPROVAL ENDPOINTS (NEW)
# ============================================================

@app.route("/api/proposals")
def get_proposals():
    """Get all payment proposals"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401

    try:
        success, data = _q("GetPendingProposals")
        if not success:
            return jsonify({"error": data}), 500

        proposals = json.loads(data)
        return jsonify(proposals)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/proposals/all")
def get_all_proposals():
    """Full multi-sig audit trail: every proposal in any state
    (PENDING / APPROVED / REJECTED / EXECUTED). Admin-only."""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        success, data = _q("GetAllProposals")
        if not success:
            return jsonify({"error": data}), 500
        return jsonify(json.loads(data))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/victims/flagged")
def get_flagged_victims():
    """FLAGGED victims awaiting admin review. Admin-only."""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        victims = fabric_stats.get_all_victims()
        flagged = [v for v in victims
                   if str(v.get("fraudStatus", "")).upper() == "FLAGGED" and not v.get("reviewedByAdmin")]
        return jsonify(flagged)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/victims/<victim_id>/review", methods=["POST"])
def review_flagged_victim(victim_id):
    """Admin review of a FLAGGED victim (ML fraud gate).
    Body: {"approve": true/false, "note": "..."} — note required on approve."""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        approve = bool(payload.get("approve", False))
        note = str(payload.get("note", "")).strip()
        if approve and not note:
            return jsonify({"error": "A review note is required when approving a flagged victim"}), 400
        success, detail = fabric_stats.invoke("ReviewFlaggedVictim", victim_id,
                                              "true" if approve else "false", note)
        if not success:
            return jsonify({"error": f"Review failed: {detail}"}), 500
        return jsonify({"success": True, "victimID": victim_id, "approved": approve,
                        "message": f"{victim_id} {'approved' if approve else 'held'} by admin review"})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/proposals/<proposal_id>")
def get_proposal(proposal_id):
    """Get single payment proposal details"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401

    try:
        success, data = _q("GetPaymentProposal", proposal_id)
        if not success:
            return jsonify({"error": data}), 404

        proposal = json.loads(data)
        return jsonify(proposal)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/proposals", methods=["POST"])
def create_proposal():
    """Create a new payment proposal"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401

    try:
        payload = request.get_json(force=True, silent=True) or {}
        victim_id = str(payload.get("victim_id", "")).strip()
        amount_bdt = float(payload.get("amount_bdt", 0))
        # FIX: accept int, '1' or 'Org1'/'Org2MSP' (the UI sends labels).
        org = _parse_org(payload.get("org", 1))
        if org not in (1, 2, 3):
            return jsonify({"error": "org must be 1, 2 or 3 (int, '2' or 'Org2')"}), 400

        if not victim_id:
            return jsonify({"error": "Victim ID required"}), 400
        if amount_bdt <= 0:
            return jsonify({"error": "Amount must be > 0"}), 400

        # FIX: use the org's real Fabric identity so ProposedBy / approvals
        # are attributed to the selected organization, not always Org1.
        success, detail = fabric_stats.invoke_as(org, "ProposeVictimPayment", victim_id, f"{amount_bdt:.2f}")

        if not success:
            return jsonify({"error": f"Proposal creation failed: {detail}"}), 500

        return jsonify({"success": True, "message": "Payment proposal created", "detail": detail})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/proposals/<proposal_id>/approve", methods=["POST"])
def approve_proposal(proposal_id):
    """Approve a payment proposal (org-specific)"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401

    try:
        # FIX: approve under the CALLING org's identity (frontend sends its
        # selected org). The old plain invoke() always signed as Org1MSP, so
        # the chaincode recorded every approval as Org1MSP → Org2/Org3 could
        # never produce a real 2-of-3 multi-sig (and got 'already approved').
        payload = request.get_json(force=True, silent=True) or {}
        org = _parse_org(payload.get("org", 1))
        if org not in (1, 2, 3):
            return jsonify({"error": "org must be 1, 2 or 3"}), 400
        success, detail = fabric_stats.invoke_as(org, "ApprovePayment", proposal_id)

        if not success:
            return jsonify({"error": f"Approval failed: {detail}"}), 500

        return jsonify({"success": True, "message": "Payment proposal approved", "detail": detail})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/proposals/<proposal_id>/reject", methods=["POST"])
def reject_proposal(proposal_id):
    """Reject a payment proposal"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401

    try:
        payload = request.get_json(force=True, silent=True) or {}
        reason = str(payload.get("reason", "No reason provided")).strip()
        org = _parse_org(payload.get("org", 1))
        if org not in (1, 2, 3):
            return jsonify({"error": "org must be 1, 2 or 3"}), 400

        success, detail = fabric_stats.invoke_as(org, "RejectPayment", proposal_id, reason)

        if not success:
            return jsonify({"error": f"Rejection failed: {detail}"}), 500

        return jsonify({"success": True, "message": "Payment proposal rejected", "detail": detail})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/proposals/<proposal_id>/execute", methods=["POST"])
def execute_proposal(proposal_id):
    """Execute an approved payment proposal"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401

    try:
        payload = request.get_json(force=True, silent=True) or {}
        receipt_hash = str(payload.get("receipt_hash", "")).strip()
        org = _parse_org(payload.get("org", 1))
        if org not in (1, 2, 3):
            return jsonify({"error": "org must be 1, 2 or 3"}), 400

        if not receipt_hash:
            return jsonify({"error": "Receipt hash required"}), 400

        success, detail = fabric_stats.invoke_as(org, "ExecutePayment", proposal_id, receipt_hash)

        if not success:
            return jsonify({"error": f"Execution failed: {detail}"}), 500

        return jsonify({"success": True, "message": "Payment executed", "detail": detail})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

# ============================================================
#  ENHANCED DONATION ENDPOINTS (with Region Support)
# ============================================================

@app.route("/api/send_payment_otp", methods=["POST"])
def send_payment_otp():
    """Send OTP for donation via SMS + email backup (rate-limited: 3/10 min per IP)"""
    if not _rate_limit("otp", _client_ip(), 3, 600):
        return jsonify({"success": False, "error": "Too many OTP requests. Try again later."}), 429
    try:
        payload = request.get_json(force=True, silent=True) or {}
        amount_bdt = float(payload.get("amount_bdt", 0))
        method_id = str(payload.get("payment_method", "")).strip().lower()
        donor_id = str(payload.get("donor_id", "")).strip().upper()
        region_id = str(payload.get("region_id", "")).strip().upper()
        donor_email = str(payload.get("email", "")).strip().lower()

        if not donor_id:
            return jsonify({"success": False, "error": "Select a donor profile"}), 400
        if method_id not in PAYMENT_METHODS:
            return jsonify({"success": False, "error": "Invalid payment method"}), 400
        if amount_bdt < 10:
            return jsonify({"success": False, "error": "Minimum donation is 10 BDT"}), 400
        if not _re.fullmatch(r"[A-Za-z0-9._%+\-]+@gmail\.com", donor_email,
                             flags=_re.IGNORECASE):
            return jsonify({
                "success": False,
                "error": "Enter a valid Gmail address to receive the OTP",
            }), 400

        accounts = _load_donor_accounts()
        try:
            _, account = _find_donor_account(accounts, donor_id, method_id)
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        available = round(float(account["Current_Balance_BDT"]), 2)
        if available < amount_bdt:
            return jsonify({
                "success": False,
                "error": f"Insufficient balance. Available ৳{available:,.2f}",
            }), 400
        mobile_raw = str(account["Mobile"])
        donor_name = str(account["Donor_Name"])

        masked_mobile = _mask_mobile(mobile_raw)
        if not masked_mobile:
            return jsonify({"success": False, "error": "Invalid mobile number"}), 400

        otp = str(random.randint(100000, 999999))
        delivery_channels = []

        _purge_expired_otps()

        # Try SMS first (FREE email-to-SMS gateway)
        sms_result = send_donation_otp_free(mobile_raw, otp)
        delivery_channels.append({
            "channel": "sms",
            "status": sms_result.get("status", "UNKNOWN"),
            "delivered": sms_result.get("delivered", False),
            "to": masked_mobile,
        })

        # Gmail is entered for this donation and is never stored in the donor
        # dataset. It is the required OTP delivery channel.
        email_result = send_email_otp(donor_email, otp)
        delivery_channels.append({
            "channel": "email",
            "status": email_result.get("status", "UNKNOWN"),
            "delivered": email_result.get("delivered", False),
            "to": donor_email,
            "reason": email_result.get("reason"),
        })

        if not email_result.get("delivered", False) and not _DEMO_MODE:
            not_configured = email_result.get("status") == "EMAIL_NOT_CONFIGURED"
            return jsonify({
                "success": False,
                "code": email_result.get("status", "EMAIL_FAILED"),
                "error": (
                    "Email delivery is not configured. Start the server with "
                    "configure_email_and_start.ps1 and a Google App Password."
                    if not_configured else
                    "OTP email could not be delivered. Verify the sender Gmail, "
                    "Google App Password, and internet connection."
                ),
                "channels": delivery_channels,
            }), 503

        # Store OTP server-side (hashed)
        _otp_store[donor_id] = {
            "otp_hash": hashlib.sha256(otp.encode()).hexdigest(),
            "expires_at": datetime.now().timestamp() + _OTP_TTL_SECONDS,
            "attempts": 0,
            "donor_id": donor_id,
            "payment_method": method_id,
            "amount_bdt": round(amount_bdt, 2),
            "region_id": region_id,
            "donor_email": donor_email,
            "donor_name": donor_name,
        }

        # Determine overall status
        any_delivered = any(ch.get("delivered") for ch in delivery_channels)
        primary_status = email_result.get("status", "UNKNOWN")

        response = {
            "success": True,
            "donor_id": donor_id,
            "masked_mobile": masked_mobile,
            "available_balance_bdt": available,
            "status": primary_status,
            "delivered": any_delivered,
            "channels": delivery_channels,
            "expires_in": _OTP_TTL_SECONDS,
            "note": "OTP sent to the Gmail address entered for this donation.",
        }
        if _DEMO_MODE:
            # Demo-only echo (BLOCKRELIEF_DEMO_MODE=1). Never enabled by
            # default: with real SMS delivery this would defeat the OTP.
            response["otp"] = otp
            response["note"] = "DEMO MODE: OTP echoed in response (no real SMS delivery)."
        return jsonify(response)
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

@app.route("/api/simulated_donation", methods=["POST"])
def simulated_donation():
    """Record donation (with optional region + Ethereum bridge)"""
    try:
        payload = request.get_json(force=True, silent=True) or {}
        amount_bdt = float(payload.get("amount_bdt", 0))
        method_id = str(payload.get("payment_method", "")).strip().lower()
        donor_id = str(payload.get("donor_id", "")).strip().upper()
        otp = str(payload.get("otp", "")).strip()
        region_id = str(payload.get("region_id", "")).strip().upper()  # NEW

        if not donor_id:
            return jsonify({"error": "Select a donor profile"}), 400
        if amount_bdt < 10:
            return jsonify({"error": "Minimum donation is 10 BDT"}), 400
        if method_id not in PAYMENT_METHODS:
            return jsonify({"error": "Invalid payment method"}), 400

        # OTP verification
        _purge_expired_otps()
        stored = _otp_store.get(donor_id)
        if stored is None:
            return jsonify({"error": "No OTP requested"}), 400
        if stored["expires_at"] < datetime.now().timestamp():
            _otp_store.pop(donor_id, None)
            return jsonify({"error": "OTP expired"}), 400
        if stored["attempts"] >= _OTP_MAX_ATTEMPTS:
            _otp_store.pop(donor_id, None)
            return jsonify({"error": "Too many OTP attempts"}), 429
        if (stored.get("payment_method") != method_id or
                round(float(stored.get("amount_bdt", 0)), 2) != round(amount_bdt, 2) or
                stored.get("region_id", "") != region_id):
            return jsonify({"error": "Donation details changed. Request a new OTP."}), 400
        if hashlib.sha256(otp.encode()).hexdigest() != stored["otp_hash"]:
            stored["attempts"] += 1
            return jsonify({"error": "Invalid OTP"}), 400

        _otp_store.pop(donor_id, None)
        donor_name = stored["donor_name"]
        donor_email = stored["donor_email"]

        # Generate a unique ID and atomically reserve this donor's wallet.
        try:
            with _DONATION_LOCK:
                df = _load_donations()
                donation_id, public_id = _next_donation_id(df)
                reservation = _reserve_donor_balance(
                    donor_id, method_id, amount_bdt, donation_id, region_id
                )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        method = PAYMENT_METHODS[method_id]
        masked_mobile = _mask_mobile(reservation["Mobile"])

        # Invoke chaincode (with region if specified). Any exception restores
        # the reserved wallet balance before returning an error.
        try:
            if region_id:
                success, detail = fabric_stats.invoke(
                    "DonateWithReference", donation_id, region_id, f"{amount_bdt:.2f}", str(method["code"]))
            else:
                success, detail = fabric_stats.invoke(
                    "DonateWithReference", donation_id, "", f"{amount_bdt:.2f}", str(method["code"]))
        except Exception as invoke_error:
            _settle_donor_balance(reservation, False, str(invoke_error))
            return jsonify({"error": f"Blockchain invoke failed: {invoke_error}"}), 500

        if not success:
            _settle_donor_balance(reservation, False, detail)
            return jsonify({"error": f"Blockchain invoke failed: {detail}"}), 500
        _settle_donor_balance(reservation, True, detail)

        # Save to CSV
        row = {
            "Donation_ID": donation_id,
            "Public_ID": public_id,
            "Donor_ID": donor_id,
            "RegionID": region_id if region_id else "GENERAL",
            "Payment_Method": method["label"],
            "Payment_Method_Code": method["code"],
            "Amount_BDT": round(amount_bdt, 2),
            "Status": "CONFIRMED",
            "TxHash": detail if detail else f"FABRIC-TX-{donation_id}",
            "Masked_Mobile": masked_mobile,
            "Donor_Name": donor_name,
            "Balance_Before_BDT": reservation["Balance_Before_BDT"],
            "Remaining_Balance_BDT": reservation["Balance_After_BDT"],
            "Gateway_Status": "OTP_VERIFIED",
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Blockchain": "hyperledger-fabric",
        }

        # Try Ethereum bridge (optional)
        if ETHEREUM_BRIDGE_AVAILABLE and detail:
            try:
                eth_tx = anchor_donation_to_ethereum(
                    fabric_tx_hash=detail,
                    amount_bdt=amount_bdt,
                    region_id=region_id if region_id else "GENERAL"
                )
                if eth_tx:
                    row["EthereumProof"] = eth_tx
                    row["EtherscanUrl"] = f"https://sepolia.etherscan.io/tx/{eth_tx}"
                    print(f"✅ Anchored to Ethereum: {eth_tx}")
            except Exception as e:
                print(f"⚠️  Ethereum anchoring failed: {e}")

        import pandas as pd
        with _DONATION_LOCK:
            df = _load_donations()
            df = (pd.DataFrame([row]) if df.empty else
                  pd.concat([df, pd.DataFrame([row])], ignore_index=True))
            _atomic_write_csv(df, DONATIONS_CSV)

        # Send SMS receipt (FREE email-to-SMS gateway)
        location = _location_for(region_id) if region_id else {}
        region_name = (location.get("nameBangla") or location.get("nameEnglish")
                       or region_id or "সাধারণ তহবিল")
        send_donation_receipt_free(masked_mobile, donor_name, amount_bdt, region_name, donation_id)

        # Send email receipt if email provided
        if donor_email and "@" in donor_email:
            try:
                email_msg = (
                    f"ধন্যবাদ {donor_name}!\n"
                    f"আপনার দান {amount_bdt:,.0f} টাকা {region_name} region-এ সফলভাবে গৃহীত হয়েছে।\n"
                    f"Donation ID: {donation_id}\n"
                    f"Blockchain-এ সংরক্ষিত।"
                )
                from email.mime.text import MIMEText
                import smtplib
                sender_email = os.getenv('SMS_SENDER_EMAIL', 'blockrelief.bd@gmail.com')
                sender_password = os.getenv('SMS_SENDER_PASSWORD')
                if sender_password:
                    msg = MIMEText(email_msg, 'plain')
                    msg['From'] = sender_email
                    msg['To'] = donor_email
                    msg['Subject'] = f'BlockRelief Donation Receipt - {donation_id}'
                    server = smtplib.SMTP('smtp.gmail.com', 587)
                    server.starttls()
                    server.login(sender_email, sender_password)
                    server.sendmail(sender_email, donor_email, msg.as_string())
                    server.quit()
                    print(f"✅ Email receipt sent to {donor_email}")
            except Exception as e:
                print(f"⚠️  Email receipt failed: {e}")

        return jsonify({"success": True, "message": "Donation confirmed", **row})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

# ============================================================
#  EXISTING ENDPOINTS (kept for backward compatibility)
# ============================================================

@app.route("/api/summary")
def summary():
    try:
        stats = fabric_stats.get_stats()
        victims = fabric_stats.get_all_victims()
        total_allocated = sum(float(v.get("allocatedAmountBDT", 0)) for v in victims)
        donated = stats.get("totalDonatedBDT", 0)
        target = stats.get("targetFundBDT", 1)
        total_victims = len(victims)
        avg_score = (sum(float(v.get("score", 0)) for v in victims) / total_victims) if total_victims else 0
        return jsonify({
            "platform": "hyperledger-fabric-v2",
            "channels": {
                "donation-channel": "Donation transactions",
                "relief-channel": "Victim + Payment + Distribution"
            },
            "chaincode": "blockrelief",
            "version": "2.0-multi-region-multi-channel",
            "total_population": 1000,
            "affected_people": stats.get("victimCount", 0),
            "verified": stats.get("victimCount", 0),
            "total_allocated_bdt": total_allocated,
            "total_distributed_bdt": stats.get("totalDistributed", 0),
            "reserve_pool_bdt": stats.get("reservePool", 0),
            "target_fund_bdt": target,
            "total_donated_bdt": donated,
            "fund_progress_pct": donated / target * 100 if target else 0,
            "distributed": stats.get("distributed", False),
            "finalized": stats.get("distributed", False),
            "avg_score": round(avg_score, 2),
            "verification_rate": 100 if total_victims else 0,
            "features": [
                "multi-region",
                "multi-org-approval",
                "ml-fraud-detection",
                "private-data-collections",
                "ethereum-bridge",
                "multi-channel"
            ]
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/fabric_stats")
def fabric_stats_endpoint():
    try:
        return jsonify(fabric_stats.get_stats())
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/victims")
def all_victims():
    try:
        victims = fabric_stats.get_all_victims()
        def _vkey(v):
            try:
                return int(str(v.get("victimID", "0")).lstrip("V"))
            except (TypeError, ValueError):
                return 0
        victims.sort(key=_vkey)
        for v in victims:
            if v.get("identityHash"):
                v["identityHash"] = v["identityHash"][:18] + "..."
        if request.args.get("raw") == "1":
            # Admin-only full detail (names as on-chain) for internal ops.
            if not _require_admin(request):
                return jsonify({"error": "Admin authentication required"}), 401
            return jsonify(victims)
        return jsonify(_public_victims(victims))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/victim")
def victim_lookup():
    try:
        vid = request.args.get("id", "").strip()
        if not vid:
            return jsonify({"found": False, "error": "id required"}), 400

        # 1) Direct victim-ID lookup (fast path)
        victim = fabric_stats.get_victim(vid)
        if victim and "error" not in victim:
            return jsonify({"found": True, **victim})

        # 2) FIX: the Recipient UI promises 'search by Victim ID or Identity
        #    Hash', but the chaincode only exposes GetVictim(victimID). Match
        #    by identityHash across GetAllVictims so the promised feature
        #    works. Accept a full hash or a >=8-char prefix.
        q = vid.lower()
        if len(q) >= 8:
            for v in fabric_stats.get_all_victims():
                h = str(v.get("identityHash", "")).lower()
                if h and (h == q or h.startswith(q)):
                    return jsonify({"found": True, **v})
        return jsonify({"found": False}), 404
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/login", methods=["POST"])
def login():
    """Admin login (rate-limited: 5 attempts / 5 min per IP)"""
    if not _rate_limit("login", _client_ip(), 5, 300):
        return jsonify({"success": False, "error": "Too many login attempts. Try again later."}), 429
    payload = request.get_json(force=True, silent=True) or {}
    username = str(payload.get("username", ""))
    password = str(payload.get("password", ""))
    if username == _ADMIN_USERNAME and password == _ADMIN_PASSWORD:
        token = secrets.token_hex(24)
        _ADMIN_TOKENS[token] = datetime.now().timestamp() + 3600
        return jsonify({"success": True, "token": token, "expires_in": 3600})
    return jsonify({"success": False, "error": "Invalid credentials"}), 401

@app.route("/api/distribute", methods=["POST"])
def distribute():
    """Global distribution finalization"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        success, detail = fabric_stats.invoke("FinalizeDistribution")
        if not success:
            return jsonify({"success": False, "error": detail}), 500
        return jsonify({"success": True, "message": "Distribution finalized"})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

# ---------------- Helpers (backward compatibility) ----------------
def _append_sms_log(mobile, message, status="SENT"):
    try:
        import pandas as pd
        if not SMS_LOG_CSV.exists():
            SMS_LOG_CSV.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(columns=["Timestamp", "Mobile", "Message", "Status", "Response"]).to_csv(SMS_LOG_CSV, index=False)
        df = pd.read_csv(SMS_LOG_CSV) if SMS_LOG_CSV.exists() else pd.DataFrame(columns=["Timestamp", "Mobile", "Message", "Status", "Response"])
        row = {
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Mobile": mobile,
            "Message": message,
            "Status": status,
            "Response": "",
        }
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
        df.to_csv(SMS_LOG_CSV, index=False)
    except Exception as e:
        print(f"⚠️  SMS log error: {e}")


# ============================================================
#  BACKWARD-COMPATIBLE ENDPOINTS (for index_fabric.html)
# ============================================================

@app.route("/api/payment_methods")
def payment_methods():
    return jsonify([{"id": key, **value} for key, value in PAYMENT_METHODS.items()])


@app.route("/api/donor-profiles")
def donor_profiles():
    """Return synthetic donor profiles with only their available accounts."""
    try:
        accounts = _load_donor_accounts()
        if accounts.empty:
            return jsonify([])
        profiles = []
        for donor_id, group in accounts.groupby("Donor_ID", sort=True):
            first = group.iloc[0]
            wallet_accounts = []
            for _, account in group.iterrows():
                method_id = str(account["Platform_ID"])
                wallet_accounts.append({
                    "platformID": method_id,
                    "platformLabel": PAYMENT_METHODS.get(method_id, {}).get(
                        "label", str(account.get("Platform_Label", method_id))
                    ),
                    "accountNumber": _mask_account_number(account["Account_Number"]),
                    "openingBalanceBDT": round(float(account["Opening_Balance_BDT"]), 2),
                    "currentBalanceBDT": round(float(account["Current_Balance_BDT"]), 2),
                    "status": str(account["Status"]),
                    "lastUpdated": str(account["Last_Updated"]),
                })
            profiles.append({
                "donorID": str(donor_id),
                "donorName": str(first["Donor_Name"]),
                "maskedMobile": _mask_mobile(first["Mobile"]),
                "totalBalanceBDT": round(sum(a["currentBalanceBDT"] for a in wallet_accounts), 2),
                "accounts": wallet_accounts,
            })
        return jsonify(profiles)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/donor-profiles/<donor_id>/transactions")
def donor_transactions(donor_id):
    """Show a donor's wallet debits without exposing other donors' accounts."""
    try:
        donor_id = str(donor_id or "").strip().upper()
        transactions = _load_donor_transactions()
        if transactions.empty or "Donor_ID" not in transactions.columns:
            return jsonify([])
        rows = transactions[transactions["Donor_ID"].astype(str).str.upper() == donor_id].copy()
        if rows.empty:
            return jsonify([])
        rows["Account_Number"] = rows["Account_Number"].map(_mask_account_number)
        numeric = ["Amount_BDT", "Balance_Before_BDT", "Balance_After_BDT"]
        for column in numeric:
            if column in rows.columns:
                rows[column] = rows[column].astype(float)
        return jsonify(rows.tail(25).iloc[::-1].fillna("").to_dict(orient="records"))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/donations")
def donations_public():
    try:
        df = _load_donations()
        if df.empty:
            return jsonify([])
        cols = ["Donation_ID", "Public_ID", "Payment_Method", "Amount_BDT",
                "Status", "Timestamp", "RegionID", "Donor_Name", "EthereumProof"]
        cols = [c for c in cols if c in df.columns]
        return jsonify(df.tail(50)[cols].iloc[::-1].fillna("").to_dict(orient="records"))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/donation_summary")
def donation_summary():
    try:
        df = _load_donations()
        if df.empty:
            return jsonify({"total_bdt": 0, "total_count": 0, "channels": []})
        total = float(df["Amount_BDT"].sum())
        channels = []
        if "Payment_Method" in df.columns:
            grp = df.groupby("Payment_Method").agg(
                Count=("Donation_ID", "count"), Total_BDT=("Amount_BDT", "sum")).reset_index()
            channels = grp.to_dict(orient="records")
        return jsonify({"total_bdt": round(total, 2), "total_count": int(len(df)), "channels": channels})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/sms_log")
def sms_log():
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        import pandas as pd
        if not SMS_LOG_CSV.exists():
            return jsonify([])
        df = pd.read_csv(SMS_LOG_CSV).tail(50)
        return jsonify(df.fillna("").astype(str).to_dict(orient="records"))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/fund_progress")
def fund_progress():
    try:
        success, data = _q("GetFundProgress")
        if not success:
            return jsonify({"error": data}), 500
        return jsonify(json.loads(data))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/registration_log")
def registration_log():
    try:
        import pandas as pd
        log_path = FABRIC_DATA_DIR / "registration_log_fabric.csv"
        if not log_path.exists():
            return jsonify([])
        df = pd.read_csv(log_path).tail(50)
        return jsonify(df.fillna("").to_dict(orient="records"))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/update_target", methods=["POST"])
def update_target():
    """Update fundraising target (admin only)"""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        new_target = float(payload.get("target_fund_bdt", 0))
        if new_target <= 0:
            return jsonify({"success": False, "error": "Target must be > 0"}), 400
        success, detail = fabric_stats.invoke("UpdateTargetFund", f"{new_target:.2f}")
        if not success:
            return jsonify({"success": False, "error": detail}), 500
        return jsonify({"success": True, "message": f"Target updated to {new_target:,.0f} BDT"})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ============================================================
#  Q1-JOURNAL NOVEL ENDPOINTS
# ============================================================
@app.route("/api/explorer")
def public_explorer():
    """Public, read-only transaction explorer (no auth)."""
    try:
        limit = min(int(request.args.get("limit", 50)), 200)
        df = _load_donations()
        donations = []
        if not df.empty:
            for _, r in df.tail(limit).iloc[::-1].iterrows():
                donations.append({
                    "tx_hash": r.get("TxHash", ""),
                    "donation_id": r.get("Donation_ID", ""),
                    "amount_bdt": float(r.get("Amount_BDT", 0) or 0),
                    "method": r.get("Payment_Method", ""),
                    "timestamp": str(r.get("Timestamp", "")),
                    # FIX: the CSV column written by /api/simulated_donation is
                    # "EthereumProof" (was "EthTxHash" here → always blank in
                    # the public explorer).
                    "eth_tx": r.get("EthereumProof", ""),
                    "etherscan_url": r.get("EtherscanUrl", ""),
                })

        stats = fabric_stats.get_stats()
        victims = fabric_stats.get_all_victims()
        regions = fabric_stats.get_all_regions()
        proposals = fabric_stats.get_pending_proposals()

        return jsonify({
            "platform": "hyperledger-fabric",
            "channel": "mychannel",
            "chaincode": "blockrelief",
            "contract_stats": stats,
            "donations": donations,
            "regions": regions if isinstance(regions, list) else [],
            "victim_count": len(victims) if isinstance(victims, list) else 0,
            "pending_proposals": proposals if isinstance(proposals, list) else [],
            "etherscan_network": "sepolia",
            "explorer_url": "https://sepolia.etherscan.io",
            "note": "Public explorer - anyone can verify donations on-chain.",
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/timeseries")
def donations_timeseries():
    """Aggregates donations into a daily time series for charting."""
    try:
        import pandas as _pd
        df = _load_donations()
        if df.empty or "Timestamp" not in df.columns:
            return jsonify({"labels": [], "totals_bdt": [], "counts": []})
        df["Date"] = _pd.to_datetime(df["Timestamp"], errors="coerce").dt.date
        df = df.dropna(subset=["Date"])
        grp = df.groupby("Date").agg(
            total_bdt=("Amount_BDT", "sum"),
            count=("Donation_ID", "count"),
        ).reset_index().sort_values("Date")
        return jsonify({
            "labels": [d.isoformat() for d in grp["Date"]],
            "totals_bdt": [float(v) for v in grp["total_bdt"]],
            "counts": [int(c) for c in grp["count"]],
        })
    except Exception as exc:
        return jsonify({"error": str(exc), "labels": [], "totals_bdt": [], "counts": []}), 200


# ============================================================
#  REAL-TIME DISASTER SEVERITY FEED
#  (replaces the old hardcoded mock — research-paper ready)
# ============================================================
# Data sources (free, no API key, verified 2026-09):
#   - River discharge : Open-Meteo Flood API (Copernicus GloFAS v4),
#                       daily river_discharge in m³/s
#   - 24h rainfall    : Open-Meteo Forecast API (daily precipitation_sum)
# Coordinates are loaded only for regions currently present on Fabric. Adding
# a region through the admin endpoint therefore expands this feed without a
# code change or server restart.

_SEVERITY_CACHE: dict = {"data": None, "ts": 0.0, "region_signature": ""}
_SEVERITY_CACHE_LOCK = threading.Lock()
_SEVERITY_CACHE_FILE = FABRIC_DATA_DIR / "severity_feed_cache.json"
# Both upstream products are daily.  Keep one honest snapshot for 24 hours
# instead of repeatedly fetching unchanged daily values.  This can be reduced
# in development without changing code.
_SEVERITY_TTL_SECONDS = max(
    300, int(os.environ.get("BLOCKRELIEF_SEVERITY_REFRESH_SECONDS", "86400"))
)


def _severity_region_signature(regions: list[dict]) -> str:
    values = sorted(
        (str(region.get("regionID", "")).upper(),
         round(float(region["latitude"]), 5),
         round(float(region["longitude"]), 5))
        for region in regions
    )
    return hashlib.sha256(json.dumps(values).encode("utf-8")).hexdigest()


def _load_persisted_severity_cache() -> None:
    if _SEVERITY_CACHE.get("data"):
        return
    try:
        saved = json.loads(_SEVERITY_CACHE_FILE.read_text(encoding="utf-8"))
        if isinstance(saved.get("data"), dict):
            _SEVERITY_CACHE.update({
                "data": saved["data"],
                "ts": float(saved.get("ts", 0)),
                "region_signature": str(saved.get("region_signature", "")),
            })
    except (FileNotFoundError, ValueError, TypeError, json.JSONDecodeError, OSError):
        pass


def _persist_severity_cache() -> None:
    temporary = _SEVERITY_CACHE_FILE.with_suffix(".json.tmp")
    payload = {
        "ts": _SEVERITY_CACHE["ts"],
        "region_signature": _SEVERITY_CACHE["region_signature"],
        "data": _SEVERITY_CACHE["data"],
    }
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    temporary.replace(_SEVERITY_CACHE_FILE)


def _fetch_json(url: str, timeout: int = 15):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "BlockRelief/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _classify_severity(discharge_ratio: float) -> str:
    """Classify flood risk RELATIVE to the current cross-region median
    discharge (self-normalising — no invented absolute thresholds).
    GloFAS discharge varies ~10x between dry and monsoon season, so a fixed
    m³/s cutoff would be meaningless; relative ranking matches how flood
    advisories compare upstream vs downstream basins."""
    if discharge_ratio >= 1.5:
        return "HIGH"
    if discharge_ratio >= 0.9:
        return "MEDIUM"
    return "LOW"


def _last_complete(series: list) -> float | None:
    """Last COMPLETED daily value: Open-Meteo daily arrays end with today
    (incomplete/forecast), so the honest 'current' value is series[-2].
    Falls back to the only value when the array is too short."""
    vals = [v for v in (series or []) if isinstance(v, (int, float))]
    if not vals:
        return None
    return float(vals[-2]) if len(vals) >= 2 else float(vals[-1])


def _active_regions() -> list[dict]:
    regions = fabric_stats.get_all_regions()
    if isinstance(regions, list) and regions:
        return [_enrich_region({**dict(region), "dataSource": "fabric"}) for region in regions]

    # The monitoring view remains useful before the local Fabric network is
    # started. Fall back to the generated registration input, while clearly
    # labelling it as dataset state rather than pretending it is on-chain.
    fallback = []
    for region_id, vulnerability in _vulnerability_region_stats().items():
        metadata = _location_for(region_id)
        fallback.append(_enrich_region({
            "regionID": region_id,
            "regionName": metadata.get("nameEnglish", region_id.title()),
            "victimCount": vulnerability["beneficiaryCount"],
            "targetFundBDT": round(vulnerability["allocatedFundBDT"] / 0.9, 2),
            "totalDonatedBDT": 0,
            "distributed": False,
            "dataSource": "registration-dataset",
        }))
    return fallback


def _build_severity_feed() -> dict:
    now = _time.time()
    active_regions = _active_regions()
    located_regions = [region for region in active_regions
                       if isinstance(region.get("latitude"), (int, float))
                       and isinstance(region.get("longitude"), (int, float))]
    signature = _severity_region_signature(located_regions)
    with _SEVERITY_CACHE_LOCK:
        _load_persisted_severity_cache()
        cached = _SEVERITY_CACHE.get("data")
        cache_age = now - float(_SEVERITY_CACHE.get("ts", 0))
        if (cached and cache_age < _SEVERITY_TTL_SECONDS
                and _SEVERITY_CACHE.get("region_signature") == signature):
            return cached

    region_ids = [str(region.get("regionID", "")).upper()
                  for region in located_regions]
    coords = [(float(region["latitude"]), float(region["longitude"]))
              for region in located_regions]
    if not coords:
        return {
            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "next_update_at": datetime.fromtimestamp(
                now + _SEVERITY_TTL_SECONDS).astimezone().isoformat(timespec="seconds"),
            "refresh_interval_hours": round(_SEVERITY_TTL_SECONDS / 3600, 2),
            "source": "Open-Meteo",
            "source_urls": [],
            "live": False,
            "regions": [],
            "notes": ["No active Fabric regions have location metadata"],
            "method": "No locations available",
        }
    lats = ",".join(f"{c[0]:.2f}" for c in coords)
    lons = ",".join(f"{c[1]:.2f}" for c in coords)

    discharge_by_region: dict = {}
    rainfall_by_region: dict = {}
    trend_by_region: dict = {}
    observed_at_by_region: dict = {}
    notes: list = []

    # --- 1) GloFAS river discharge (multi-location single request) ---
    # past_days=8 gives a 7-day lookback for the trend indicator.
    try:
        url = ("https://flood-api.open-meteo.com/v1/flood"
               f"?latitude={lats}&longitude={lons}"
               "&daily=river_discharge&past_days=8&forecast_days=1")
        fd = _fetch_json(url)
        for region_id, entry in zip(region_ids, fd if isinstance(fd, list) else [fd]):
            daily = entry.get("daily") or {}
            q = _last_complete(daily.get("river_discharge"))
            if q is not None:
                discharge_by_region[region_id] = round(q, 2)
                # Observed date = the date of the last COMPLETE day
                times = daily.get("time") or []
                if len(times) >= 2:
                    observed_at_by_region[region_id] = times[-2]
                # 3-day trend: last complete day vs 3 days before it
                vals = [v for v in (daily.get("river_discharge") or [])
                        if isinstance(v, (int, float))]
                if len(vals) >= 4 and vals[-4] > 0:
                    trend_by_region[region_id] = round((vals[-2] - vals[-4]) / vals[-4] * 100, 1)
    except Exception as e:
        notes.append(f"GloFAS discharge unavailable: {e}")

    # --- 2) Observed 24h rainfall per region ---
    try:
        url = ("https://api.open-meteo.com/v1/forecast"
               f"?latitude={lats}&longitude={lons}"
               "&daily=precipitation_sum&past_days=2&forecast_days=1&timezone=Asia%2FDhaka")
        rd = _fetch_json(url)
        for region_id, entry in zip(region_ids, rd if isinstance(rd, list) else [rd]):
            r = _last_complete((entry.get("daily") or {}).get("precipitation_sum"))
            if r is not None:
                rainfall_by_region[region_id] = round(r, 1)
    except Exception as e:
        notes.append(f"Rainfall unavailable: {e}")

    # --- 3) Affected = beneficiaries registered ON-CHAIN per region ---
    affected_by_region: dict = {rid: 0 for rid in region_ids}
    flagged_by_region: dict = {rid: 0 for rid in region_ids}
    try:
        for v in fabric_stats.get_all_victims():
            rid = str(v.get("regionID", "")).upper()
            if rid in affected_by_region:
                affected_by_region[rid] += 1
                if str(v.get("fraudStatus", "")).upper() == "FLAGGED":
                    flagged_by_region[rid] += 1
    except Exception:
        pass  # chain down → keep zeros rather than failing the whole feed

    # --- 4) Severity = discharge vs cross-region median ---
    discharges = sorted(discharge_by_region.values())
    median_q = discharges[len(discharges) // 2] if discharges else 0.0

    regions = []
    region_lookup = {str(region.get("regionID", "")).upper(): region
                     for region in located_regions}
    for region_id in region_ids:
        q = discharge_by_region.get(region_id)
        ratio = (q / median_q) if (q is not None and median_q > 0) else None
        metadata = region_lookup[region_id]
        regions.append({
            "region": region_id,
            "regionName": metadata.get("regionName", region_id),
            "nameEnglish": metadata.get("nameEnglish", metadata.get("regionName", region_id)),
            "nameBangla": metadata.get("nameBangla", ""),
            "district": metadata.get("district", ""),
            "division": metadata.get("division", ""),
            "latitude": metadata.get("latitude"),
            "longitude": metadata.get("longitude"),
            "river_discharge_m3s": q,                                # GloFAS, m³/s
            "severity": _classify_severity(ratio) if ratio is not None else "UNKNOWN",
            "discharge_vs_median": round(ratio, 2) if ratio is not None else None,
            "trend_3d_pct": trend_by_region.get(region_id),          # % change vs 3 days ago
            "observed_at": observed_at_by_region.get(region_id),     # date of last complete day
            "rainfall_mm_24h": rainfall_by_region.get(region_id),    # Open-Meteo, mm
            "affected": affected_by_region.get(region_id, 0),        # on-chain count
            "flagged": flagged_by_region.get(region_id, 0),
        })

    feed = {
        # This is the time the real upstream snapshot was fetched. It remains
        # unchanged while cached, allowing the browser to show a truthful age.
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "next_update_at": datetime.fromtimestamp(
            now + _SEVERITY_TTL_SECONDS).astimezone().isoformat(timespec="seconds"),
        "refresh_interval_hours": round(_SEVERITY_TTL_SECONDS / 3600, 2),
        "source": "Copernicus GloFAS v4 via Open-Meteo Flood API + Open-Meteo observations",
        "source_urls": [
            "https://open-meteo.com/en/docs/flood-api",
            "https://open-meteo.com/en/docs",
        ],
        "live": bool(discharge_by_region or rainfall_by_region),
        "regions": regions,
        "notes": notes,
        "method": ("severity = river discharge vs cross-region median (self-normalising); "
                   "affected = beneficiaries registered on-chain per region"),
    }
    with _SEVERITY_CACHE_LOCK:
        _SEVERITY_CACHE["data"] = feed
        _SEVERITY_CACHE["ts"] = now
        _SEVERITY_CACHE["region_signature"] = signature
        try:
            _persist_severity_cache()
        except OSError as exc:
            feed["notes"].append(f"Could not persist severity cache: {exc}")
    return feed


@app.route("/api/severity")
def severity_feed():
    """REAL disaster severity feed: GloFAS river discharge + observed rainfall
    per region, joined with on-chain beneficiary counts. Served from a
    24-hour cache; on upstream failure returns the last good snapshot
    (live:false) instead of fabricating data."""
    try:
        return jsonify(_build_severity_feed())
    except Exception as exc:
        cached = _SEVERITY_CACHE.get("data")
        if cached:
            return jsonify(cached)
        return jsonify({"error": str(exc), "regions": [], "live": False}), 200


@app.route("/api/map/regions")
def map_regions():
    """Return one map-ready record per region currently stored on Fabric.

    Relief accounting is sourced from the ledger while environmental fields
    come from the cached live feed. A region without coordinates is returned
    with ``mappable:false`` so data-quality problems stay visible instead of
    silently dropping relief records.
    """
    try:
        active = _active_regions()
        severity = _build_severity_feed()
        flood_by_id = {str(item.get("region", "")).upper(): item
                       for item in severity.get("regions", [])}
        vulnerability_by_id = _vulnerability_region_stats()
        result = []
        for region in active:
            region_id = str(region.get("regionID", "")).upper()
            flood = flood_by_id.get(region_id, {})
            vulnerability = vulnerability_by_id.get(region_id, {})
            latitude, longitude = region.get("latitude"), region.get("longitude")
            result.append({
                "regionID": region_id,
                "regionName": region.get("regionName", region_id),
                "nameEnglish": region.get("nameEnglish", region.get("regionName", region_id)),
                "nameBangla": region.get("nameBangla", ""),
                "district": region.get("district", ""),
                "division": region.get("division", ""),
                "latitude": latitude,
                "longitude": longitude,
                "mappable": isinstance(latitude, (int, float)) and isinstance(longitude, (int, float)),
                "dataSource": region.get("dataSource", "fabric"),
                "victimCount": int(region.get("victimCount", vulnerability.get(
                    "beneficiaryCount", flood.get("affected", 0))) or 0),
                "flaggedCount": int(flood.get("flagged", 0) or 0),
                "targetFundBDT": float(region.get("targetFundBDT", 0) or 0),
                "totalDonatedBDT": float(region.get("totalDonatedBDT", 0) or 0),
                "reservePoolBDT": float(region.get("reservePoolBDT", 0) or 0),
                "distributed": bool(region.get("distributed", False)),
                "vulnerability": vulnerability,
                "flood": {
                    "severity": flood.get("severity", "UNKNOWN"),
                    "rainfall24h": flood.get("rainfall_mm_24h"),
                    "riverDischarge": flood.get("river_discharge_m3s"),
                    "trend3dPct": flood.get("trend_3d_pct"),
                    "observedAt": flood.get("observed_at"),
                },
            })
        return jsonify({
            "updatedAt": severity.get("updated_at"),
            "nextUpdateAt": severity.get("next_update_at"),
            "refreshIntervalHours": severity.get("refresh_interval_hours", 24),
            "live": severity.get("live", False),
            "source": severity.get("source"),
            "ledgerAvailable": any(region.get("dataSource") == "fabric" for region in active),
            "vulnerabilityMethod": methodology(),
            "regions": result,
        })
    except Exception as exc:
        return jsonify({"error": str(exc), "live": False, "regions": []}), 500


@app.route("/api/fraud/check", methods=["POST"])
def fraud_check():
    """Score a single victim through the Isolation-Forest model."""
    try:
        payload = request.get_json(force=True, silent=True) or {}
        victim_data = {
            "name": str(payload.get("name", "")),
            "score": float(payload.get("score", 0)),
        }
        region_count = int(payload.get("region_victim_count", 0))
        from fraud_detector import check_victim_fraud
        status, explanation = check_victim_fraud(victim_data, region_count)
        return jsonify({
            "fraudStatus": status,
            "explanation": explanation,
            "victim": victim_data,
            "regionVictimCount": region_count,
        })
    except Exception as exc:
        return jsonify({"error": str(exc), "fraudStatus": "VALID",
                        "explanation": "Fraud detector unavailable"}), 200


# ============================================================
#  v2 : Cross-Chain Ethereum Bridge (informational)
# ============================================================
@app.route("/api/eth/status")
def eth_status():
    """Report whether the Ethereum bridge is configured."""
    try:
        from bridge.fabric_to_eth import FabricEthereumBridge
        bridge = FabricEthereumBridge()
        return jsonify({
            "bridge_enabled": bridge.w3 is not None,
            "contract_address": getattr(bridge, "contract_address", None),
            "account": getattr(bridge.account, "address", None) if getattr(bridge, "account", None) else None,
            "note": "Set INFURA_API_KEY, ETH_PRIVATE_KEY, PROOF_ANCHOR_CONTRACT "
                    "environment variables to enable live anchoring.",
        })
    except Exception as exc:
        return jsonify({"bridge_enabled": False, "error": str(exc)}), 200


@app.route("/api/eth/proof", methods=["POST"])
def eth_proof_anchor():
    """Anchor a Fabric donation proof on Ethereum Sepolia (admin-only)."""
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        from bridge.fabric_to_eth import FabricEthereumBridge
        payload = request.get_json(force=True, silent=True) or {}
        bridge = FabricEthereumBridge()
        if bridge.w3 is None or bridge.account is None:
            return jsonify({"success": False,
                            "error": "Bridge not configured "
                                     "(INFURA_API_KEY/ETH_PRIVATE_KEY missing)"}), 400

        tx_hash = bridge.anchor_donation(
            fabric_tx_hash=str(payload.get("fabric_tx_hash", "")),
            amount_bdt=float(payload.get("amount_bdt", 0)),
            region_id=str(payload.get("region_id", "")),
        )
        if not tx_hash:
            return jsonify({"success": False, "error": "Anchoring failed"}), 500
        return jsonify({"success": True, "eth_tx_hash": tx_hash,
                        "etherscan_url": f"https://sepolia.etherscan.io/tx/{tx_hash}"})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


# ============================================================
#  MAIN
# ============================================================

def _volunteer_sync_loop() -> None:
    """Poll the volunteer inbox without ever blocking Flask request threads."""
    while True:
        try:
            result = _VOLUNTEER_SYNC.sync_once()
            if result.get("synced"):
                _VULNERABILITY_CACHE.update({"mtime": None, "regions": {}})
                _SEVERITY_CACHE.update({"data": None, "ts": 0.0})
                print(f"Volunteer CSV sync: {result['synced']} synced; "
                      f"regions={result.get('changedRegions', [])}")
            elif result.get("failed"):
                print(f"Volunteer CSV sync: {result['failed']} row(s) failed; "
                      "see data/volunteer_entries.csv")
        except Exception as exc:
            print(f"Volunteer CSV sync error: {exc}")
        threading.Event().wait(_VOLUNTEER_SYNC_INTERVAL)

if __name__ == "__main__":
    print("=" * 60)
    print("  BlockRelief-Fabric v2 API (Enhanced)")
    print("  http://127.0.0.1:5001")
    print("=" * 60)
    print("\n✅ FEATURES:")
    print("  - Multi-region support")
    print("  - Multi-org payment approval")
    print("  - ML fraud detection integration")
    print("  - Ethereum bridge (if configured)")
    print("  - SMS gateway (FREE email-to-SMS)")
    print("  - Multi-channel architecture")
    print("  - Backward compatible with index_fabric.html")
    print("\n" + "=" * 60 + "\n")
    threading.Thread(target=_volunteer_sync_loop, name="volunteer-csv-sync",
                     daemon=True).start()
    app.run(debug=False, port=5001)
