"""
============================================================
  Block-Relief : Fabric Flask API (Full, v2.2)
============================================================
  Hyperledger Fabric chaincode data + donation simulation
  serve করার জন্য। Original frontend (React) এই API থেকে
  Fabric-এর live state দেখাবে।

  Endpoints (v2 + legacy):
    /api/summary, /api/fabric_stats, /api/victims, /api/victim
    /api/payment_methods, /api/send_payment_otp
    /api/simulated_donation, /api/donations, /api/donation_summary
    /api/sms_log, /api/registration_log, /api/distribute
    --- v2 ---
    /api/regions, /api/region/<id>/stats, /api/region/<id>/victims
    /api/region/<id>/distribute, /api/region/<id>/initialize, /api/region/<id>/donate
    /api/proposals, POST /api/proposals  (alias of /api/proposals/propose)
    /api/proposals/<id>, /api/proposals/<id>/approve
    /api/proposals/<id>/reject, /api/proposals/<id>/execute
    /api/fraud/check
    /api/eth/status, /api/eth/proof
    --- q1 ---
    /api/explorer (public transaction explorer)
    /api/severity (current disaster severity feed)
    /api/timeseries (donations over time)

  Run:
    python backend/fabric_api.py
    → http://127.0.0.1:5001
============================================================
"""

import os
import pathlib
import sys

# Make `bridge/`, `fraud_detector.py`, etc. importable from anywhere.
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import hashlib
import os
import random
import secrets
import sys
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request
from flask_cors import CORS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fabric_stats

FABRIC_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DONATIONS_CSV = FABRIC_DATA_DIR / "donations_fabric.csv"
SMS_LOG_CSV = FABRIC_DATA_DIR / "sms_log_fabric.csv"

PAYMENT_METHODS = {
    "bkash": {"label": "bKash Simulation", "code": 1},
    "nagad": {"label": "Nagad Simulation", "code": 2},
    "rocket": {"label": "Rocket Simulation", "code": 3},
    "bank_card": {"label": "Bank/Card Simulation", "code": 4},
}

app = Flask(__name__)
# Ensure JSON responses preserve UTF-8 (Bengali explanations).
app.config["JSON_AS_ASCII"] = False
app.json.ensure_ascii = False  # type: ignore[attr-defined]
# CORS restricted to the local frontend(s) only.
CORS(app, origins=[
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:5000",
    "http://localhost:5000",
    "null",  # file:// pages send Origin: null
])

# ---------------- Security stores (in-memory, demo-grade) ----------------
# OTP store: key = masked mobile, value = {otp_hash, expires_at, attempts}
_otp_store: dict = {}
_OTP_TTL_SECONDS = 300          # 5 minutes
_OTP_MAX_ATTEMPTS = 3
# Admin auth: credentials from env (demo fallback is clearly labelled).
_ADMIN_USERNAME = os.getenv("BLOCKRELIEF_ADMIN_USERNAME", "admin")
_ADMIN_PASSWORD = os.getenv("BLOCKRELIEF_ADMIN_PASSWORD", "blockrelief2026")  # DEMO ONLY
_ADMIN_TOKENS: dict = {}              # token -> expiry

def _require_admin(request):
    """Validate the Authorization bearer token for admin-only endpoints."""
    auth = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "", 1).strip() if auth.startswith("Bearer") else ""
    if not token or token not in _ADMIN_TOKENS:
        return False
    if _ADMIN_TOKENS[token] < datetime.now().timestamp():
        _ADMIN_TOKENS.pop(token, None)
        return False
    return True


# ---------------- Helpers ----------------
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
    serial = last_num + 1
    return f"{prefix}{serial:04d}", f"ANON-{serial:04d}"


def _load_donations():
    import pandas as pd
    if DONATIONS_CSV.exists():
        return pd.read_csv(DONATIONS_CSV)
    return pd.DataFrame()


def _append_sms_log(mobile: str, message: str, status: str) -> None:
    import pandas as pd
    row = {
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Mobile": mobile,
        "Message": message[:300],
        "Status": status,
        "Response": "",
    }
    if SMS_LOG_CSV.exists():
        df = pd.concat([pd.read_csv(SMS_LOG_CSV), pd.DataFrame([row])], ignore_index=True)
    else:
        df = pd.DataFrame([row])
    df.to_csv(SMS_LOG_CSV, index=False)


# ---------------- Fabric state ----------------
@app.route("/api/fabric_stats")
def fabric_stats_endpoint():
    try:
        return jsonify(fabric_stats.get_stats())
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/summary")
def summary():
    try:
        stats = fabric_stats.get_stats()
        victims = fabric_stats.get_all_victims()
        total_allocated = sum(float(v.get("allocatedAmountBDT", 0)) for v in victims)
        donated = stats.get("totalDonatedBDT", 0)
        target = stats.get("targetFundBDT", 1)
        return jsonify({
            "platform": "hyperledger-fabric",
            "channel": "mychannel",
            "chaincode": "blockrelief",
            "total_population": 1000,
            "affected_people": stats.get("victimCount", 0),
            "verified": stats.get("victimCount", 0),
            "rejected": 0,
            "verification_rate": 100.0,
            "total_allocated_bdt": total_allocated,
            "total_distributed_bdt": stats.get("totalDistributed", 0),
            "reserve_pool_bdt": stats.get("reservePool", 0),
            "target_fund_bdt": target,
            "total_donated_bdt": donated,
            "fund_progress_pct": donated / target * 100 if target else 0,
            "distributed": stats.get("distributed", False),
            "finalized": stats.get("finalized", False),
            "avg_score": round(sum(float(v.get("score", 0)) for v in victims) / max(len(victims), 1), 2),
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/victims")
def all_victims():
    try:
        victims = fabric_stats.get_all_victims()
        def _vkey(v):
            try:
                return int(v.get("victimID", 0))
            except (TypeError, ValueError):
                return 0
        victims.sort(key=_vkey)
        # Public list: shorten identity hash (privacy), keep the rest.
        for v in victims:
            if v.get("identityHash"):
                v["identityHash"] = v["identityHash"][:18] + "..."
        return jsonify(victims)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/victim")
def victim_lookup():
    try:
        vid = request.args.get("id", "")
        if not vid:
            return jsonify({"found": False, "error": "id required"}), 400
        victim = fabric_stats.get_victim(vid)
        if not victim or "error" in victim:
            victims = fabric_stats.get_all_victims()
            victim = next((v for v in victims if v.get("identityHash") == vid), None)
            if not victim:
                return jsonify({"found": False}), 404
        return jsonify({"found": True, **victim})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/fund_progress")
def fund_progress():
    try:
        return jsonify(fabric_stats.get_fund_progress())
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/registration_log")
def registration_log():
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    log_path = Path(__file__).resolve().parent / "registration_log_fabric.csv"
    if not log_path.exists():
        return jsonify([])
    import pandas as pd
    df = pd.read_csv(log_path)
    return jsonify(df.fillna("").to_dict(orient="records"))


# ---------------- Donation flow ----------------
@app.route("/api/payment_methods")
def payment_methods():
    return jsonify([{"id": key, **value} for key, value in PAYMENT_METHODS.items()])


@app.route("/api/send_payment_otp", methods=["POST"])
def send_payment_otp():
    try:
        payload = request.get_json(force=True, silent=True) or {}
        amount_bdt = float(payload.get("amount_bdt", 0))
        method_id = str(payload.get("payment_method", "")).strip().lower()
        mobile_raw = str(payload.get("mobile", "")).strip()
        email = str(payload.get("email", "")).strip()
        donor_name = str(payload.get("donor_name", "")).strip() or "Anonymous"
        region_id = str(payload.get("region_id", "")).strip()

        if method_id not in PAYMENT_METHODS:
            return jsonify({"success": False, "error": "Invalid payment method"}), 400
        if amount_bdt < 10:
            return jsonify({"success": False, "error": "Minimum simulated donation is 10 BDT"}), 400

        masked_mobile = _mask_mobile(mobile_raw)
        if not masked_mobile:
            return jsonify({"success": False, "error": "Invalid mobile number"}), 400

        otp = str(random.randint(100000, 999999))
        method_label = PAYMENT_METHODS[method_id]["label"]
        message = (
            "Block-Relief Gateway (Fabric)\n"
            f"{method_label}\n"
            f"Amount: {amount_bdt:,.0f} BDT\n"
            f"OTP: {otp}\n"
            "Simulation only — no real money will be deducted."
        )
        _append_sms_log(masked_mobile, message, status="SIMULATED_OTP")

        # Store OTP server-side (hashed) with expiry + attempt limit.
        # The raw OTP is returned ONLY because this is a demo simulator.
        _otp_store[masked_mobile] = {
            "otp_hash": hashlib.sha256(otp.encode()).hexdigest(),
            "expires_at": datetime.now().timestamp() + _OTP_TTL_SECONDS,
            "attempts": 0,
            "amount": amount_bdt,
            "method": method_id,
            "email": email,
            "donor_name": donor_name,
            "region_id": region_id,
        }

        # Build per-channel delivery report — frontend expects j.channels[].
        channels = []
        sms_status = "SIMULATED"
        sms_delivered = False
        try:
            from sms_gateway import send_sms
            sms_ok, sms_detail = send_sms(masked_mobile, message)
            sms_status = "DELIVERED" if sms_ok else f"SIMULATED ({sms_detail})"
            sms_delivered = bool(sms_ok)
        except Exception as exc:
            sms_status = f"SIMULATED ({exc})"
        channels.append({
            "channel": "sms",
            "status": sms_status,
            "delivered": sms_delivered,
            "to": masked_mobile,
        })

        email_status = "SKIPPED"
        email_delivered = False
        if email:
            try:
                from sms_gateway import send_email
                em_ok, em_detail = send_email(
                    email,
                    subject=f"BlockRelief OTP — {amount_bdt:,.0f} BDT",
                    body=f"Dear {donor_name},\n\nYour OTP for {amount_bdt:,.0f} BDT "
                         f"donation to BlockRelief is: {otp}\n\nValid for 5 minutes.\n\n"
                         "Simulation only — no real money will be deducted."
                )
                email_status = "DELIVERED" if em_ok else f"FAILED ({em_detail})"
                email_delivered = bool(em_ok)
            except Exception as exc:
                email_status = f"FAILED ({exc})"
            channels.append({
                "channel": "email",
                "status": email_status,
                "delivered": email_delivered,
                "to": email,
            })

        return jsonify({
            "success": True,
            "otp": otp,
            "masked_mobile": masked_mobile,
            "status": "SIMULATED_OTP",
            "expires_in": _OTP_TTL_SECONDS,
            "note": "DEMO only — OTP returned for simulation",
            "channels": channels,
        })
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/simulated_donation", methods=["POST"])
def simulated_donation():
    try:
        payload = request.get_json(force=True, silent=True) or {}
        amount_bdt = float(payload.get("amount_bdt", 0))
        method_id = str(payload.get("payment_method", "")).strip().lower()
        masked_mobile = _mask_mobile(payload.get("mobile", ""))
        otp = str(payload.get("otp", "")).strip()

        if amount_bdt < 10:
            return jsonify({"error": "Minimum simulated donation is 10 BDT"}), 400
        if method_id not in PAYMENT_METHODS:
            return jsonify({"error": "Invalid payment method"}), 400

        # ---- Server-side OTP verification ----
        stored = _otp_store.get(masked_mobile)
        if stored is None:
            return jsonify({"error": "No OTP requested for this number"}), 400
        if stored["expires_at"] < datetime.now().timestamp():
            _otp_store.pop(masked_mobile, None)
            return jsonify({"error": "OTP expired — request a new one"}), 400
        if stored["attempts"] >= _OTP_MAX_ATTEMPTS:
            _otp_store.pop(masked_mobile, None)
            return jsonify({"error": "Too many OTP attempts"}), 429
        if hashlib.sha256(otp.encode()).hexdigest() != stored["otp_hash"]:
            stored["attempts"] += 1
            return jsonify({"error": "Invalid OTP"}), 400
        # OTP valid → consume it
        _otp_store.pop(masked_mobile, None)

        # Generate the donation ID FIRST so the on-chain reference matches
        # the CSV record (traceability).
        df = _load_donations()
        donation_id, public_id = _next_donation_id(df)
        method = PAYMENT_METHODS[method_id]

        # Invoke DonateWithReference on Fabric chaincode (2-org endorsement).
        # The same donation ID is stored on-chain and in the CSV.
        success, detail = fabric_stats.invoke(
            "DonateWithReference", donation_id, f"{amount_bdt:.2f}", str(method["code"]))
        if not success:
            return jsonify({"error": f"Blockchain invoke failed: {detail}"}), 500

        row = {
            "Donation_ID": donation_id,
            "Public_ID": public_id,
            "Payment_Method": method["label"],
            "Payment_Method_Code": method["code"],
            "Amount_BDT": round(amount_bdt, 2),
            "Status": "CONFIRMED",
            "TxHash": "FABRIC-TX-" + donation_id,
            "Masked_Mobile": masked_mobile,
            "Gateway_Status": "OTP_VERIFIED",
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Channel_Type": "SIMULATED_NON_WALLET",
            "Blockchain": "hyperledger-fabric",
        }
        import pandas as pd
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
        df.to_csv(DONATIONS_CSV, index=False)

        _append_sms_log(masked_mobile,
                        f"Block-Relief (Fabric)\nDonation confirmed: {amount_bdt:,.0f} BDT\nRef: {donation_id}",
                        status="CONFIRMED")

        # v2: best-effort Ethereum anchoring (does NOT block the donation).
        # Disabled when the operator has not configured the bridge.
        try:
            from bridge.fabric_to_eth import FabricEthereumBridge
            bridge = FabricEthereumBridge()
            if bridge.w3 is not None and bridge.account is not None:
                eth_tx = bridge.anchor_donation(
                    fabric_tx_hash=row["TxHash"],
                    amount_bdt=amount_bdt,
                    region_id="",
                )
                if eth_tx:
                    row["EthTxHash"] = eth_tx
                    row["EtherscanUrl"] = f"https://sepolia.etherscan.io/tx/{eth_tx}"
        except Exception:
            # Bridge errors are never fatal for the donation flow.
            pass

        return jsonify({"success": True, "message": "Donation confirmed on Hyperledger Fabric", **row})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/donations")
def donations_public():
    try:
        df = _load_donations()
        if df.empty:
            return jsonify([])
        cols = ["Donation_ID", "Public_ID", "Payment_Method", "Amount_BDT",
                "Status", "Timestamp", "Channel_Type"]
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


# ---------------- Admin auth ----------------
@app.route("/api/login", methods=["POST"])
def login():
    """Admin login — returns a bearer token for admin endpoints."""
    payload = request.get_json(force=True, silent=True) or {}
    username = str(payload.get("username", ""))
    password = str(payload.get("password", ""))
    if username == _ADMIN_USERNAME and password == _ADMIN_PASSWORD:
        token = secrets.token_hex(24)
        _ADMIN_TOKENS[token] = datetime.now().timestamp() + 3600  # 1 hour
        return jsonify({"success": True, "token": token, "expires_in": 3600})
    return jsonify({"success": False, "error": "Invalid admin credentials"}), 401


# ---------------- Admin action: finalize distribution ----------------
@app.route("/api/distribute", methods=["POST"])
def distribute():
    """Trigger FinalizeDistribution on the Fabric chaincode (admin only)."""
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        stats = fabric_stats.get_stats()
        if stats.get("distributed"):
            return jsonify({"success": False, "error": "Distribution already finalized"}), 400
        success, detail = fabric_stats.invoke("FinalizeDistribution")
        if not success:
            return jsonify({"success": False, "error": detail}), 500
        return jsonify({"success": True, "message": "Distribution finalized on Fabric"})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


# ---------------- Admin action: dynamic target ----------------
@app.route("/api/update_target", methods=["POST"])
def update_target():
    """Raise/change the fundraising target dynamically (admin only).
    Re-scales every victim's need-weighted (score) allocation so the
    victim pool stays 90% of the new target."""
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        new_target = float(payload.get("target_fund_bdt", 0))
        if new_target <= 0:
            return jsonify({"success": False, "error": "Target must be > 0"}), 400
        stats = fabric_stats.get_stats()
        if stats.get("distributed"):
            return jsonify({"success": False, "error": "Distribution already finalized"}), 400
        success, detail = fabric_stats.invoke("UpdateTargetFund", f"{new_target:.2f}")
        if not success:
            return jsonify({"success": False, "error": detail}), 500
        return jsonify({"success": True, "message": f"Target updated to {new_target:,.0f} BDT", "target_fund_bdt": new_target})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


# ============================================================
#  v2 : Multi-Region endpoints
# ============================================================
@app.route("/api/regions")
def list_regions():
    try:
        regions = fabric_stats.get_all_regions()
        return jsonify(regions if isinstance(regions, list) else [])
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/region/<region_id>/stats")
def region_stats(region_id: str):
    try:
        region = fabric_stats.get_region(region_id)
        if not region or "error" in region:
            return jsonify({"error": f"Region {region_id} not found"}), 404

        victims = fabric_stats.get_region_victims(region_id)
        donations = fabric_stats.get_region_donations(region_id)

        total_allocated = sum(float(v.get("allocatedAmountBDT", 0)) for v in victims)
        paid_count = sum(1 for v in victims if v.get("paid"))
        target = float(region.get("targetFundBDT", 0))
        donated = float(region.get("totalDonatedBDT", 0))

        return jsonify({
            **region,
            "victims": victims,
            "victimCount": len(victims),
            "paidCount": paid_count,
            "donationCount": len(donations),
            "totalAllocatedBDT": total_allocated,
            "fundProgressPct": (donated / target * 100) if target else 0,
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/region/<region_id>/victims")
def region_victims(region_id: str):
    """Lightweight victim list for a single region. Used by dashboard_v2.html."""
    try:
        victims = fabric_stats.get_region_victims(region_id)
        return jsonify(victims if isinstance(victims, list) else [])
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/region/<region_id>/initialize", methods=["POST"])
def initialize_region(region_id: str):
    """Admin-only — creates a new region on the ledger."""
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        region_name = str(payload.get("region_name", region_id)).strip()
        target = float(payload.get("target_fund_bdt", 0))
        if target <= 0:
            return jsonify({"success": False, "error": "target_fund_bdt must be > 0"}), 400
        ok, detail = fabric_stats.initialize_region(region_id, region_name, target)
        return jsonify({"success": ok, "detail": detail,
                        "regionID": region_id, "targetFundBDT": target})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/region/<region_id>/donate", methods=["POST"])
def region_donate(region_id: str):
    """Record a donation earmarked for a specific region."""
    try:
        payload = request.get_json(force=True, silent=True) or {}
        amount_bdt = float(payload.get("amount_bdt", 0))
        if amount_bdt < 10:
            return jsonify({"success": False, "error": "Minimum donation is 10 BDT"}), 400
        ok, detail = fabric_stats.donate_to_region(region_id, amount_bdt)
        return jsonify({"success": ok, "detail": detail,
                        "regionID": region_id, "amount_bdt": amount_bdt})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/region/<region_id>/distribute", methods=["POST"])
def region_distribute(region_id: str):
    """Admin-only — call FinalizeRegionDistribution for one region."""
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        region = fabric_stats.get_region(region_id)
        if not region or "error" in region:
            return jsonify({"success": False, "error": f"Region {region_id} not found"}), 404
        if region.get("distributed"):
            return jsonify({"success": False,
                            "error": f"Region {region_id} already finalized"}), 400
        ok, detail = fabric_stats.finalize_region_distribution(region_id)
        return jsonify({"success": ok, "detail": detail,
                        "regionID": region_id})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


# ============================================================
#  v2 : Multi-Sig Payment Proposals
# ============================================================
@app.route("/api/proposals")
def list_proposals():
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        proposals = fabric_stats.get_pending_proposals()
        return jsonify(proposals if isinstance(proposals, list) else [])
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/proposals/all")
def list_all_proposals():
    """Inspect proposals in every state (admin-only)."""
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        # Reuse pending list — chaincode only exposes GetPendingProposals.
        # For full audit, this would normally page through a richer query.
        pending = fabric_stats.get_pending_proposals()
        return jsonify(pending if isinstance(pending, list) else [])
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/proposals/<proposal_id>")
def get_proposal(proposal_id: str):
    if not _require_admin(request):
        return jsonify({"error": "Admin authentication required"}), 401
    try:
        proposal = fabric_stats.get_payment_proposal(proposal_id)
        if not proposal or "error" in proposal:
            return jsonify({"found": False, "proposalID": proposal_id}), 404
        return jsonify({"found": True, **proposal})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/proposals/<proposal_id>/approve", methods=["POST"])
def approve_proposal(proposal_id: str):
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        ok, detail = fabric_stats.approve_payment(proposal_id)
        return jsonify({"success": ok, "detail": detail, "proposalID": proposal_id})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/proposals/<proposal_id>/reject", methods=["POST"])
def reject_proposal(proposal_id: str):
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        reason = str(payload.get("reason", "No reason provided")).strip()
        ok, detail = fabric_stats.reject_payment(proposal_id, reason)
        return jsonify({"success": ok, "detail": detail, "proposalID": proposal_id})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/proposals/<proposal_id>/execute", methods=["POST"])
def execute_proposal(proposal_id: str):
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        receipt_hash = str(payload.get("receipt_hash", "")).strip()
        if not receipt_hash:
            return jsonify({"success": False,
                            "error": "receipt_hash is required"}), 400
        ok, detail = fabric_stats.execute_payment(proposal_id, receipt_hash)
        return jsonify({"success": ok, "detail": detail, "proposalID": proposal_id})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/proposals/propose", methods=["POST"])
def propose_payment():
    """Create a new multi-sig payment proposal (admin-only)."""
    if not _require_admin(request):
        return jsonify({"success": False, "error": "Admin authentication required"}), 401
    try:
        payload = request.get_json(force=True, silent=True) or {}
        victim_id = str(payload.get("victim_id", "")).strip()
        amount_bdt = float(payload.get("amount_bdt", 0))
        if not victim_id or amount_bdt <= 0:
            return jsonify({"success": False,
                            "error": "victim_id and positive amount_bdt required"}), 400
        ok, detail = fabric_stats.propose_victim_payment(victim_id, amount_bdt)
        return jsonify({"success": ok, "detail": detail,
                        "victim_id": victim_id, "amount_bdt": amount_bdt})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@app.route("/api/proposals", methods=["POST"])
def create_proposal_alias():
    """Alias for /api/proposals/propose — used by multi_sig_admin.html."""
    return propose_payment()


# ============================================================
#  v2 : ML Fraud Detection
# ============================================================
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
#  Q1-JOURNAL NOVEL ENDPOINTS
# ============================================================
@app.route("/api/explorer")
def public_explorer():
    """Public, read-only transaction explorer (no auth).
    Returns aggregated data suitable for a blockchain-explorer style page
    where anyone can verify donations and distributions."""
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
                    "eth_tx": r.get("EthTxHash", ""),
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
            "note": "Public explorer — anyone can verify donations on-chain.",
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


@app.route("/api/severity")
def severity_feed():
    """Disaster severity feed (mocked for demo — in production it would pull
    from BWDB / OpenWeather / Copernicus EMS)."""
    # Static snapshot — replace with live feed integration for production.
    feed_data = [
            {"region": "SYLHET",    "severity": "HIGH",   "river_level_m": 6.8, "rainfall_mm_24h": 142, "affected": 215},
            {"region": "KURIGRAM",  "severity": "MEDIUM", "river_level_m": 5.4, "rainfall_mm_24h": 98,  "affected": 78},
            {"region": "SUNAMGANJ", "severity": "MEDIUM", "river_level_m": 5.1, "rainfall_mm_24h": 86,  "affected": 56},
            {"region": "NETROKONA", "severity": "LOW",    "river_level_m": 4.2, "rainfall_mm_24h": 64,  "affected": 41},
            {"region": "FENI",      "severity": "MEDIUM", "river_level_m": 4.9, "rainfall_mm_24h": 92,  "affected": 30},
        ]
    return jsonify({
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "BWDB/FABDEMO snapshot",
        "regions": feed_data,
    })


if __name__ == "__main__":
    print("=" * 50)
    print("  Block-Relief Fabric API (Full, v2.2)")
    print("  http://127.0.0.1:5001")
    print("=" * 50)
    app.run(debug=False, port=5001)
