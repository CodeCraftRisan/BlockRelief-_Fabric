#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
============================================================
  Block-Relief : Dataset Generator (multi-region, Phase 1.1)
============================================================
  Generates the registration dataset for EVERY region campaign:

    data/blockchain_registration_input.csv   <- combined (all regions)
    data/regions/SYLHET.csv                  <- Sylhet campaign only
    data/regions/KURIGRAM.csv                <- Kurigram campaign only
    data/regions/SUNAMGANJ.csv               <- Sunamganj campaign only
    data/regions/NETROKONA.csv               <- Netrokona campaign only
    data/regions/FENI.csv                    <- Feni campaign only

  Per-region victim pools (each region has its OWN campaign size,
  minimum 400 — never the same size twice):
    SYLHET    : 460 victims
    KURIGRAM  : 430 victims
    SUNAMGANJ : 420 victims
    NETROKONA : 410 victims
    FENI      : 400 victims
    TOTAL     : 2120 victims, V001..V2120 (shared zero-padded ID space)

  Region targets (SCOPE.md §4): 300k/250k/200k/150k/100k (sum 1M).
  Allocation_i = 0.90 × T_region × (score_i / Σ score_in_region)
    → per-region allocation sum EXACTLY 0.9 × target (±0.01)
    → global sum EXACTLY 900,000 (±0.05)
  Vulnerability_Score is calculated with the reproducible Fuzzy-AHP model in
  backend/fuzzy_vulnerability.py from five generated household criteria.
  NID = sha256("nid-<index>") — unique per victim (privacy-safe hash).
  Registration_Timestamp: random moment in flood window
  (2026-08-01 → 2026-08-15, 15-min grid), deterministic.

  Usage:
    python data/generate_dataset.py                 # write all CSVs
    python data/generate_dataset.py --check         # write + self-check PASS/FAIL
    python data/generate_dataset.py --out FILE      # custom combined output path

  Definition of done (--check + actual PASS):
    - 2120 rows total, V001..V2120 in order
    - per-region rows == that region's configured pool size
    - per-region sum == 0.9×T_region (±0.01), total == 900,000 (±0.05)
    - 2120 unique NID hashes
    - every region pool >= 400 and != any other region's pool
============================================================
"""

import argparse
import hashlib
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import numpy as np

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "backend"))
from fuzzy_vulnerability import calculate_score

# ---- Locked parameters (SCOPE.md §4) ----
REGIONS = {
    "SYLHET":    300_000,
    "KURIGRAM":  250_000,
    "SUNAMGANJ": 200_000,
    "NETROKONA": 150_000,
    "FENI":      100_000,
}

# Each region runs its own campaign with its own victim pool size
# (min 400, all different). Sum = 2120 victims.
REGION_VICTIM_COUNTS = {
    "SYLHET":    460,
    "KURIGRAM":  430,
    "SUNAMGANJ": 420,
    "NETROKONA": 410,
    "FENI":      400,
}
MIN_VICTIMS_PER_REGION = 400

# Synthetic scenario intensity used to make the five demonstration campaigns
# meaningfully different while every household is still scored by the same
# Fuzzy-AHP model. These factors affect raw water-depth and damage inputs, not
# the final score directly.
REGION_HAZARD_FACTORS = {
    "SYLHET": 1.75,
    "SUNAMGANJ": 1.50,
    "KURIGRAM": 1.20,
    "NETROKONA": 0.85,
    "FENI": 0.65,
}

TOTAL_TARGET = sum(REGIONS.values())                    # 1,000,000
VICTIM_POOL_TOTAL = round(TOTAL_TARGET * 0.9, 2)        # 900,000
TOTAL_VICTIMS = sum(REGION_VICTIM_COUNTS.values())      # 2120

SEED = 42
FLOOD_START = datetime(2026, 8, 1, 6, 0)
FLOOD_END = datetime(2026, 8, 15, 22, 0)

# Bangladeshi name pools (realistic)
FIRST_NAMES = [
    "Rahim", "Karim", "Jahangir", "Mokbul", "Abdul", "Jalal", "Hasan", "Mizanur",
    "Rashed", "Shafiq", "Ruble", "Kamal", "Salam", "Rafi", "Nazrul", "Fahim",
    "Sajid", "Tanvir", "Imran", "Sabbir", "Rasel", "Mahbub", "Shahin", "Tarek",
    "Asif", "Rakib", "Naim", "Jubayer", "Arif", "Saiful", "Milon", "Shohag",
    "Runa", "Hasina", "Rahima", "Ayesha", "Khadija", "Farida", "Rashida", "Shirin",
    "Rekha", "Nasrin", "Selina", "Anwara", "Momena", "Zahura", "Rokeya", "Saleha",
    "Mariam", "Taslima", "Shahnaz", "Nargis", "Parvin", "Sabina", "Roksana", "Halima",
]
LAST_NAMES = [
    "Hossain", "Rahman", "Islam", "Uddin", "Khan", "Ahmed", "Miah", "Sheikh",
    "Sarker", "Mondal", "Biswas", "Chowdhury", "Das", "Haque", "Talukder", "Molla",
    "Gazi", "Haldar", "Aktar", "Bhuiyan", "Khandaker", "Salim", "Alam", "Kabir",
]


def gen_profiles(n, seed, hazard_factor=1.0):
    """Generate deterministic synthetic household inputs, not final scores."""
    rng = np.random.default_rng(seed)
    return [{
        "water_depth_m": round(float(np.clip(rng.gamma(1.8, 0.65) * hazard_factor, 0, 3.5)), 2),
        "house_damage_pct": round(float(np.clip(rng.beta(2.2, 2.8) * 100 * hazard_factor, 0, 100)), 1),
        "household_size": int(rng.integers(2, 11)),
        "monthly_income_bdt": int(np.clip(rng.lognormal(9.45, 0.48), 4_000, 40_000)),
        "vulnerable_members": int(np.clip(rng.poisson(1.15), 0, 5)),
    } for _ in range(n)]


def make_allocation(scores, region_target):
    s = np.asarray(scores, dtype=float)
    ssum = s.sum()
    pool = round(region_target * 0.9, 2)
    raw = pool * (s / ssum)
    raw = np.round(raw, 2)
    # distribute rounding diff onto the largest allocation
    diff = round((pool - raw.sum()).item(), 2)
    if diff != 0:
        i = int(np.argmax(raw))
        raw[i] = round(raw[i].item() + diff, 2)
    return raw


def gen_name(rng):
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def gen_timestamps(n, rng):
    """n random timestamps on a 15-min grid inside the flood window (unique)."""
    total_slots = int((FLOOD_END - FLOOD_START) / timedelta(minutes=15)) + 1
    slots = rng.sample(range(total_slots), n)
    slots.sort()
    return [FLOOD_START + timedelta(minutes=15 * s) for s in slots]


def build_dataset(seed=SEED):
    """Return (combined_df, {region: region_df})."""
    rng = random.Random(seed)
    rows = []
    per_region = {}
    vid = 1
    for region, target in REGIONS.items():
        n = REGION_VICTIM_COUNTS[region]
        profiles = gen_profiles(n, seed + vid, REGION_HAZARD_FACTORS[region])
        scores = np.asarray([calculate_score(profile)[0] for profile in profiles])
        allocs = make_allocation(scores, target)
        ts = gen_timestamps(n, rng)
        region_rows = []
        for k in range(n):
            victim_id = f"V{vid:03d}"
            nid_hash = hashlib.sha256(f"nid-{vid:06d}".encode()).hexdigest()
            row = {
                "Victim_ID": victim_id,
                "NID": nid_hash,
                "Name": gen_name(rng),
                "Water_Depth_M": profiles[k]["water_depth_m"],
                "House_Damage_Pct": profiles[k]["house_damage_pct"],
                "Household_Size": profiles[k]["household_size"],
                "Monthly_Income_BDT": profiles[k]["monthly_income_bdt"],
                "Vulnerable_Members": profiles[k]["vulnerable_members"],
                "Vulnerability_Score": round(float(scores[k]), 4),
                "Allocated_Fund_BDT": round(float(allocs[k]), 2),
                "RegionID": region,
                "Registration_Timestamp": ts[k].strftime("%Y-%m-%d %H:%M"),
                "Fraud_Status": "VALID",
            }
            rows.append(row)
            region_rows.append(row)
            vid += 1
        per_region[region] = pd.DataFrame(region_rows)
    return pd.DataFrame(rows), per_region


def run_check(df, per_region):
    """Returns (passed: bool, lines: list[str])."""
    lines = []
    ok = True

    def _p(cond):
        nonlocal ok
        ok &= bool(cond)
        return "PASS" if cond else "FAIL"

    # 1. row count + ID scheme
    lines.append(f"Rows: {len(df)} (expect {TOTAL_VICTIMS}) -> {_p(len(df) == TOTAL_VICTIMS)}")
    ids = df["Victim_ID"].tolist()
    expect_ids = [f"V{i:03d}" for i in range(1, TOTAL_VICTIMS + 1)]
    lines.append(f"ID scheme V001..V{TOTAL_VICTIMS:03d}: {_p(ids == expect_ids)} (first {ids[0]}, last {ids[-1]})")

    # 2. NID unique
    uniq = df["NID"].nunique()
    lines.append(f"Unique NID: {uniq}/{len(df)} -> {_p(uniq == len(df))}")

    # 3. per-region victim counts (each region has its OWN pool size, >= 400)
    lines.append(f"Per-region pools (each >= {MIN_VICTIMS_PER_REGION}, all different):")
    sizes = []
    for r in REGIONS:
        n = int((df["RegionID"] == r).sum())
        expected = REGION_VICTIM_COUNTS[r]
        sizes.append(n)
        stat = _p(n == expected and n >= MIN_VICTIMS_PER_REGION)
        lines.append(f"  {r}: {n} victims (expect {expected}) -> {stat}")
    lines.append(f"  pool sizes unique: {sizes} -> {_p(len(set(sizes)) == len(sizes))}")

    # 4. per-region allocation sum == 0.9×target
    lines.append("Per-region allocation sum vs 0.9×target:")
    for r, t in REGIONS.items():
        got = df.loc[df.RegionID == r, "Allocated_Fund_BDT"].sum()
        exp = round(t * 0.9, 2)
        stat = _p(abs(got - exp) <= 0.01)
        lines.append(f"  {r}: sum={got:.2f} target90%={exp:.2f} -> {stat}")

    # 5. global sum == 900,000 (±0.05)
    total = df["Allocated_Fund_BDT"].sum()
    stat = _p(abs(total - VICTIM_POOL_TOTAL) <= 0.05)
    lines.append(f"Total allocation: {total:.2f} (expect {VICTIM_POOL_TOTAL:.2f}) -> {stat}")

    # 6. score 0-1
    lines.append(f"Score range: {df['Vulnerability_Score'].min():.3f}..{df['Vulnerability_Score'].max():.3f} -> "
                 + _p(df["Vulnerability_Score"].between(0, 1).all()))

    # 7. score reproducibility from the stored Fuzzy-AHP inputs
    criteria_cols = ["Water_Depth_M", "House_Damage_Pct", "Household_Size",
                     "Monthly_Income_BDT", "Vulnerable_Members"]
    lines.append(f"Fuzzy-AHP criteria present: {_p(all(c in df.columns for c in criteria_cols))}")
    sample_ok = True
    for _, row in df.iloc[::max(1, len(df) // 25)].iterrows():
        calculated, _ = calculate_score({
            "water_depth_m": row["Water_Depth_M"],
            "house_damage_pct": row["House_Damage_Pct"],
            "household_size": row["Household_Size"],
            "monthly_income_bdt": row["Monthly_Income_BDT"],
            "vulnerable_members": row["Vulnerable_Members"],
        })
        sample_ok &= abs(calculated - float(row["Vulnerability_Score"])) < 0.0001
    lines.append(f"Stored scores reproduce from Fuzzy-AHP inputs: {_p(sample_ok)}")

    # 8. timestamp present
    lines.append(f"Timestamp column present: {_p('Registration_Timestamp' in df.columns)}")

    # 9. per-region files complete
    for r, rdf in per_region.items():
        alloc_sum = rdf["Allocated_Fund_BDT"].sum()
        exp = round(REGIONS[r] * 0.9, 2)
        stat = _p(len(rdf) == REGION_VICTIM_COUNTS[r] and abs(alloc_sum - exp) <= 0.01)
        lines.append(f"  region file {r}.csv: {len(rdf)} rows, alloc {alloc_sum:.2f} -> {stat}")

    return ok, lines


def main():
    parser = argparse.ArgumentParser(description="Generate BlockRelief multi-region registration dataset")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "blockchain_registration_input.csv"))
    parser.add_argument("--check", action="store_true", help="write CSVs then run self-check pass/fail")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()

    df, per_region = build_dataset(args.seed)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(f"Wrote combined dataset: {len(df)} rows -> {out}")

    regions_dir = out.parent / "regions"
    regions_dir.mkdir(parents=True, exist_ok=True)
    for region, rdf in per_region.items():
        rpath = regions_dir / f"{region}.csv"
        rdf.to_csv(rpath, index=False)
        print(f"Wrote region dataset: {len(rdf)} rows -> {rpath}")

    ok, lines = run_check(df, per_region)
    print("\n===== SELF-CHECK =====")
    for l in lines:
        print("  " + l)
    print("===== RESULT:", "ALL PASS" if ok else "FAILURES PRESENT", "=====")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
