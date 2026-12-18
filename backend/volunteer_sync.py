"""Volunteer CSV -> Fuzzy-AHP -> Hyperledger Fabric synchronization.

Volunteers add rows to ``data/volunteer_entries.csv``. Pending rows are
validated, scored, registered, allocation-rebalanced, and copied into the
canonical registration dataset used by the map. Status is written back to the
inbox so every input has an auditable outcome.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from datetime import datetime
from pathlib import Path

import pandas as pd

import fabric_stats
from fuzzy_vulnerability import calculate_score
from register_all import invoke_register, score_victim


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INBOX = ROOT / "data" / "volunteer_entries.csv"
MASTER_CSV = ROOT / "data" / "blockchain_registration_input.csv"
LOCATIONS_FILE = ROOT / "data" / "region_locations.json"

INBOX_COLUMNS = [
    "Entry_ID", "Victim_ID", "NID", "Name", "Water_Depth_M",
    "House_Damage_Pct", "Household_Size", "Monthly_Income_BDT",
    "Vulnerable_Members", "RegionID", "RegionName", "District", "Division",
    "Latitude", "Longitude", "Target_Fund_BDT", "Registration_Timestamp",
    "Sync_Status", "Sync_Detail", "Vulnerability_Score",
    "Allocated_Fund_BDT", "Fraud_Status", "Synced_At",
]

MASTER_COLUMNS = [
    "Victim_ID", "NID", "Name", "Water_Depth_M", "House_Damage_Pct",
    "Household_Size", "Monthly_Income_BDT", "Vulnerable_Members",
    "Vulnerability_Score", "Allocated_Fund_BDT", "RegionID",
    "Registration_Timestamp", "Fraud_Status",
]


def _text(value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).strip()


def _number(row, column: str, minimum: float, maximum: float) -> float:
    raw = _text(row.get(column))
    if not raw:
        raise ValueError(f"{column} is required")
    value = float(raw)
    if not minimum <= value <= maximum:
        raise ValueError(f"{column} must be between {minimum} and {maximum}")
    return value


def _region_id(value) -> str:
    result = re.sub(r"[^A-Z0-9_-]", "", _text(value).upper())
    if not result or len(result) > 40:
        raise ValueError("RegionID must contain 1-40 letters, numbers, '-' or '_'")
    return result


def _identity_hash(value) -> str:
    raw = _text(value)
    if not raw:
        raise ValueError("NID is required")
    if re.fullmatch(r"[0-9a-fA-F]{64}", raw):
        return raw.lower()
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _read_locations() -> dict:
    try:
        return json.loads(LOCATIONS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _write_locations(locations: dict) -> None:
    temporary = LOCATIONS_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(locations, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    temporary.replace(LOCATIONS_FILE)


def _atomic_csv(df: pd.DataFrame, path: Path) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    df.to_csv(temporary, index=False)
    temporary.replace(path)


class VolunteerCsvSynchronizer:
    def __init__(self, inbox: Path = DEFAULT_INBOX):
        self.inbox = Path(inbox)
        self.lock = threading.Lock()
        self.last_result = {"checked": 0, "synced": 0, "failed": 0,
                            "lastRun": None, "changedRegions": []}

    def status(self) -> dict:
        result = dict(self.last_result)
        result["inbox"] = str(self.inbox)
        if self.inbox.exists():
            df = pd.read_csv(self.inbox, dtype=str).fillna("")
            counts = df.get("Sync_Status", pd.Series(dtype=str)).value_counts().to_dict()
            result["rows"] = len(df)
            result["statusCounts"] = counts
        return result

    def _ensure_region(self, row, region_id: str, regions: dict) -> None:
        if region_id in regions:
            return
        locations = _read_locations()
        known = locations.get(region_id, {})
        region_name = _text(row.get("RegionName")) or known.get("nameEnglish") or region_id.title()
        district = _text(row.get("District")) or known.get("district") or region_name
        division = _text(row.get("Division")) or known.get("division", "")
        latitude_raw = _text(row.get("Latitude")) or _text(known.get("latitude"))
        longitude_raw = _text(row.get("Longitude")) or _text(known.get("longitude"))
        target_raw = _text(row.get("Target_Fund_BDT"))
        if not latitude_raw or not longitude_raw:
            raise ValueError("new region requires Latitude and Longitude")
        if not target_raw:
            raise ValueError("new region requires Target_Fund_BDT")
        latitude, longitude, target = float(latitude_raw), float(longitude_raw), float(target_raw)
        if not (20.5 <= latitude <= 26.7 and 88.0 <= longitude <= 92.8):
            raise ValueError("region coordinates must be inside Bangladesh")
        if target <= 0:
            raise ValueError("Target_Fund_BDT must be positive")
        ok, detail = fabric_stats.initialize_region(region_id, region_name, target)
        if not ok:
            raise RuntimeError(f"Fabric region creation failed: {detail}")
        locations[region_id] = {
            "district": district, "division": division,
            "latitude": latitude, "longitude": longitude,
            "nameBangla": _text(known.get("nameBangla")),
            "nameEnglish": region_name,
        }
        _write_locations(locations)
        regions[region_id] = {"regionID": region_id, "regionName": region_name,
                              "targetFundBDT": target}

    def _append_master(self, normalized: dict) -> None:
        master = pd.read_csv(MASTER_CSV) if MASTER_CSV.exists() else pd.DataFrame(columns=MASTER_COLUMNS)
        if "Victim_ID" in master and normalized["Victim_ID"] in set(master["Victim_ID"].astype(str)):
            master.loc[master["Victim_ID"].astype(str) == normalized["Victim_ID"], MASTER_COLUMNS] = [
                normalized[column] for column in MASTER_COLUMNS
            ]
        else:
            new_row = pd.DataFrame([{column: normalized[column] for column in MASTER_COLUMNS}])
            master = new_row if master.empty else pd.concat([master, new_row], ignore_index=True)
        _atomic_csv(master, MASTER_CSV)

    def sync_once(self) -> dict:
        with self.lock:
            result = {"checked": 0, "synced": 0, "failed": 0,
                      "lastRun": datetime.now().isoformat(timespec="seconds"),
                      "changedRegions": []}
            if not self.inbox.exists():
                pd.DataFrame(columns=INBOX_COLUMNS).to_csv(self.inbox, index=False)
                self.last_result = result
                return result
            inbox = pd.read_csv(self.inbox, dtype=str).fillna("")
            for column in INBOX_COLUMNS:
                if column not in inbox.columns:
                    inbox[column] = ""
            retryable = {"", "PENDING", "RETRY", "ALLOCATION_PENDING"}
            pending = inbox[inbox["Sync_Status"].str.upper().isin(retryable)]
            if pending.empty:
                self.last_result = result
                return result

            regions = {str(item.get("regionID", "")).upper(): item
                       for item in fabric_stats.get_all_regions()}
            victims = {str(item.get("victimID", "")): item
                       for item in fabric_stats.get_all_victims()}
            affected_regions = set()
            normalized_by_index = {}

            for index, row in pending.iterrows():
                result["checked"] += 1
                try:
                    victim_id = _text(row.get("Victim_ID"))
                    if not re.fullmatch(r"V[A-Z0-9_-]{1,30}", victim_id.upper()):
                        raise ValueError("Victim_ID must start with V and contain letters/numbers")
                    victim_id = victim_id.upper()
                    name = _text(row.get("Name"))
                    if not name:
                        raise ValueError("Name is required")
                    region_id = _region_id(row.get("RegionID"))
                    profile = {
                        "water_depth_m": _number(row, "Water_Depth_M", 0, 10),
                        "house_damage_pct": _number(row, "House_Damage_Pct", 0, 100),
                        "household_size": int(_number(row, "Household_Size", 1, 30)),
                        "monthly_income_bdt": _number(row, "Monthly_Income_BDT", 0, 1_000_000),
                        "vulnerable_members": int(_number(row, "Vulnerable_Members", 0, 30)),
                    }
                    score, _ = calculate_score(profile)
                    self._ensure_region(row, region_id, regions)
                    timestamp = _text(row.get("Registration_Timestamp")) or datetime.now().strftime("%Y-%m-%d %H:%M")
                    fraud_status, fraud_reason = score_victim(name, score, sum(
                        1 for victim in victims.values() if victim.get("regionID") == region_id), timestamp)
                    identity_hash = _identity_hash(row.get("NID"))
                    if victim_id not in victims:
                        ok, detail = invoke_register(victim_id, region_id, identity_hash, name,
                                                     score, 1.0, fraud_status)
                        if not ok:
                            raise RuntimeError(f"Fabric registration failed: {detail}")
                    affected_regions.add(region_id)
                    normalized_by_index[index] = {
                        "Victim_ID": victim_id, "NID": identity_hash, "Name": name,
                        "Water_Depth_M": profile["water_depth_m"],
                        "House_Damage_Pct": profile["house_damage_pct"],
                        "Household_Size": profile["household_size"],
                        "Monthly_Income_BDT": profile["monthly_income_bdt"],
                        "Vulnerable_Members": profile["vulnerable_members"],
                        "Vulnerability_Score": score, "Allocated_Fund_BDT": 0,
                        "RegionID": region_id, "Registration_Timestamp": timestamp,
                        "Fraud_Status": fraud_status, "fraud_reason": fraud_reason,
                    }
                except Exception as exc:
                    inbox.at[index, "Sync_Status"] = "FAILED"
                    inbox.at[index, "Sync_Detail"] = str(exc)[:240]
                    result["failed"] += 1

            for region_id in sorted(affected_regions):
                ok, detail = fabric_stats.invoke("RecalculateRegionAllocations", region_id)
                if not ok:
                    for index, item in normalized_by_index.items():
                        if item["RegionID"] == region_id:
                            inbox.at[index, "Sync_Status"] = "ALLOCATION_PENDING"
                            inbox.at[index, "Sync_Detail"] = str(detail)[:240]
                            result["failed"] += 1
                    continue
                region_victims = {str(item.get("victimID")): item
                                  for item in fabric_stats.get_region_victims(region_id)}
                for index, item in normalized_by_index.items():
                    if item["RegionID"] != region_id:
                        continue
                    ledger = region_victims.get(item["Victim_ID"], {})
                    item["Allocated_Fund_BDT"] = float(ledger.get("allocatedAmountBDT", 0))
                    self._append_master(item)
                    inbox.at[index, "Vulnerability_Score"] = item["Vulnerability_Score"]
                    inbox.at[index, "Allocated_Fund_BDT"] = item["Allocated_Fund_BDT"]
                    inbox.at[index, "Fraud_Status"] = item["Fraud_Status"]
                    inbox.at[index, "NID"] = item["NID"]
                    inbox.at[index, "Sync_Status"] = "SYNCED"
                    inbox.at[index, "Sync_Detail"] = "Registered and allocations recalculated on Fabric"
                    inbox.at[index, "Synced_At"] = datetime.now().isoformat(timespec="seconds")
                    result["synced"] += 1
                result["changedRegions"].append(region_id)

            _atomic_csv(inbox[INBOX_COLUMNS], self.inbox)
            self.last_result = result
            return result
