# BlockRelief - Hyperledger Fabric (Final)

> **Safety Backup Note:** এটা আলাদা workspace। আসল Ganache project
> (`E:\fixed BlockRelief - Copy\...`) সম্পূর্ণ untouched।

## 🎉 সম্পূর্ণ হয়ে গেছে!

**৪২০ জন affected beneficiary Hyperledger Fabric blockchain-এ registered,
donation, distribution, bank credit, receipt + SMS সব কাজ করছে।
সম্পূর্ণ React frontend Fabric-এর সাথে connect করা আছে।**

---

## Folder Structure

```
BlockRelief-Fabric/
├── chaincode/blockrelief/
│   ├── go.mod
│   ├── blockrelief.go        # Solidity → Go chaincode
│   └── go.sum
├── backend/
│   ├── fabric_api_v2.py       # Flask API (port 5001 — frontend serve করে)
│   ├── fabric_stats.py       # Chaincode query/invoke helper
│   ├── register_all.py       # ৪২০ জন register script
│   ├── fabric_distribute.py  # Off-chain distribution (bank+receipt+SMS)
│   ├── registration_log_fabric.csv
│   └── requirements.txt
├── frontend/
│   ├── index_fabric.html    # সম্পূর্ণ React dashboard (Admin/Donor/Recipient)
│   └── fabric_dashboard.html # Simple stats dashboard
├── data/
│   ├── bank_accounts_fabric.csv
│   ├── receipts_fabric.csv
│   ├── receipts_fabric/      # Individual receipt files
│   └── sms_log_fabric.csv
├── network/connection-profile.json
├── docs/INSTALL.md
├── *.sh                      # WSL helper scripts
└── run_all.ps1               # পুরো pipeline এক কমান্ডে
```

---

## 📊 Final Blockchain State

> ⚠️ **Phase 0 integrity note:** nicho table-e values **target state** (Phase 1 clean
> run-er por e hobe — current on-chain state depends on last run; verify korte
> `GetContractStats` query karo). Fund math fix (`SCOPE.md` §4: region target
> 300/250/200/150/100k, 90/10 split) implement-er por e table e SATHE match korbe.

| Metric | Value (target) |
|--------|-------|
| Channel | `mychannel` |
| Chaincode | `blockrelief` (v2 — multi-region) |
| Endorsement | Org1 + Org2 (2-org) |
| Registered Victims | **420** (V001–V420) |
| Target Fund | 1,000,000 BDT |
| Total Donated | 1,000,000 BDT (100%) |
| Victim Pool Distributed | 900,000 BDT |
| Reserve Pool | 100,000 BDT |
| Distribution Finalized | ✅ |

---

## 🔄 Full Pipeline Flow

```
Population Registry (1000)
    → Flood Alert → 420 affected detected
    → Household criteria → Fuzzy memberships → AHP-weighted score
    → Verified → Score-weighted allocation (900,000 BDT)
    → [FABRIC] RegisterVictim × 420        ← register_all.py
    → [FABRIC] Donate 1,000,000            ← chaincode
    → [FABRIC] FinalizeDistribution        ← chaincode (reserve 100k)
    → [OFF-CHAIN] Bank credit (bank_accounts_fabric.csv)
    → [OFF-CHAIN] Receipt (receipts_fabric.csv, SHA-256)
    → [OFF-CHAIN] SMS (sms_log_fabric.csv, Bengali)
    → [API] fabric_api_v2.py → http://127.0.0.1:5001/ (frontend) | fabric_dashboard.html
```

---

## 🚀 How to Run (Windows)

### সম্পূর্ণ pipeline এক কমান্ডে:
```powershell
# Docker Desktop চালু আছে নিশ্চিত করো, তারপর:
cd E:\BlockRelief-Fabric
powershell -ExecutionPolicy Bypass -File run_all.ps1
```

### Frontend দেখতে:
```powershell
.venv\Scripts\python.exe backend\fabric_api_v2.py   # API চালু (http://127.0.0.1:5001) — frontendও serve করে
# browser-এ http://127.0.0.1:5001/ খুলো (React dashboard)
# অথবা: http://127.0.0.1:5001/fabric_dashboard.html (simple stats)
```

### অথবা ধাপে ধাপে:
```bash
# 1. Network + chaincode deploy (WSL)
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/rebuild_deploy.sh

# 2. ৪২০ জন register (Windows)
python backend/register_all.py

# 3. Donate + Finalize (WSL)
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/test_lifecycle.sh

# 4. Off-chain distribution (Windows)
python backend/fabric_distribute.py

# 5. API + Dashboard
.venv\Scripts\python.exe backend\fabric_api_v2.py   # → http://127.0.0.1:5001/ (frontend সহ)
```

---

## 🔑 Chaincode Functions (সব tested)

| Function | Type | Purpose |
|----------|------|---------|
| `RegisterVictim` | invoke | প্রাপক নিবন্ধন (2-org endorsement + overwrite protection) |
| `RecalculateRegionAllocations` | invoke | নতুন নিবন্ধনের পরে regional 90% pool score অনুযায়ী পুনর্বণ্টন |
| `Donate` | invoke | দান (append-only record, MVCC safe) |
| `DonateWithReference` | invoke | সিমুলেটেড গেটওয়ে দান |
| `UpdateTargetFund` | invoke | টার্গেট আপডেট |
| `FinalizeDistribution` | invoke | বিতরণ finalize (reserve 10%) |
| `RecordVictimPayment` | invoke | **একজন প্রাপকের paid status + receipt hash on-chain** |
| `WithdrawReserve` | invoke | রিজার্ভ উত্তোলন (reason সহ) |
| `GetVictim` | query | প্রাপক খোঁজা |
| `GetAllVictims` | query | সব প্রাপক (range query) |
| `GetAllDonations` | query | সব দান |
| `GetContractStats` | query | সিস্টেম স্টেট |
| `GetFundProgress` | query | ফান্ড প্রগ্রেস |
| `GetDistributionProgress` | query | বিতরণ প্রগ্রেস |

**Chaincode Events:** `VictimRegistered`, `DonationRecorded`, `DistributionFinalized`,
`VictimPaymentRecorded`, `ReserveWithdrawn`, `TargetFundUpdated` — প্রতিটা write-এ emit হয়।

---

## 🔒 Security & Correctness Improvements (v2)

| Issue (Code Review থেকে) | Fix |
|---|---|
| **Victim paid status on-chain নাই** | `RecordVictimPayment` — paid=true, reliefAmount, paymentReference, receiptHash |
| **Victim ID overwrite risk** | `RegisterVictim`-এ existing victimID check |
| **Float সঠিকতা** | Amounts BDT-তে consistent (frontend-এ integer display) |
| **Admin = শুধু Org member** | Certificate `OU=admin` + MSP check (base64-decoded identity) |
| **Shared counter MVCC** | Donations append-only + range query count |
| **Unused code** | Donor struct, donor counter বাদ |
| **Explicit endorsement policy** | `-ccep "AND('Org1MSP.peer','Org2MSP.peer')"` deploy |
| **OTP bypass** | OTP server-side store (hash + expiry + attempt limit), backend verify |
| **Admin API auth** | `/api/login` + Bearer token, `/api/distribute` require token (401 otherwise) |
| **Receipt anchoring** | Receipt SHA-256 + ReceiptID on-chain → হ্যাশ মিলিয়ে verify করা যায় |
| **Reserve withdrawal** | Reason required + audit event |

---

## ✅ Receipt Cryptographic Verification

প্রতিটা victim-এর on-chain `receiptHash` CSV receipt-এর SHA-256-এর সাথে হুবহু মিলে।
কেউ receipt-টা hash করলে on-chain record-এর সাথে match করবে:

```python
import sys, pandas as pd
sys.path.insert(0, r'backend'); import fabric_stats
v = fabric_stats.get_victim('1')
row = pd.read_csv(r'data\receipts_fabric.csv')
row = row[row['ReceiptID']==v['paymentReference']].iloc[0]
assert v['receiptHash'] == row['ReceiptHash']   # MATCH!
```

---

## 🎓 Fabric Concepts Learned (Thesis-এর জন্য)

1. **Endorsement Policy** — প্রতিটা transaction-এ Org1 + Org2 দুইটা-ই endorse করে।
   → "Permissioned Blockchain: multiple organizations approve every transaction"
2. **MVCC Concurrency** — shared counter-এ read-modify-write করলে parallel transaction
   conflict করে invalid হয়। সমাধান: **range query** দিয়ে count।
3. **Identity-based Access** — wallet address না, X.509 certificate identity।
4. **No Native Crypto** — Fabric-এ ETH transfer নেই; amounts BDT-তে stored,
   off-chain bank simulator handles disbursement।

---

## API Endpoints (backend/fabric_api_v2.py, port 5001)

| Endpoint | Returns |
|----------|---------|
| `/api/summary` | dashboard summary |
| `/api/fabric_stats` | full chaincode state |
| `/api/victims` | সব 420 জন |
| `/api/victim?id=` | single victim |
| `/api/fund_progress` | [donated, target, %] |
| `/api/payment_methods` | bKash/Nagad/Rocket/Bank |
| `/api/donor-profiles` | simulated donors and only the accounts each donor owns |
| `/api/donor-profiles/<id>/transactions` | donor wallet debit history and remaining balances |
| `/api/send_payment_otp` | OTP generate (demo) |
| `/api/simulated_donation` | account debit → Fabric Donate invoke → confirmed/reversed wallet entry |
| `/api/donations` | দানের list |
| `/api/donation_summary` | দানের aggregate |
| `/api/sms_log` | SMS log |
| `/api/distribute` | FinalizeDistribution trigger |
| `/api/registration_log` | registration log |
| `/api/regions` | সব Fabric relief region + location metadata |
| `/api/location-catalog` | canonical region locations for form pickers |
| `/api/map/regions` | combined map data: ledger totals + live flood/weather |
| `/api/region/<id>/initialize` | admin-only location-aware region creation |
| `/api/volunteer-sync/status` | CSV watcher status and row counts (no PII) |
| `/api/volunteer-sync` | admin-only immediate CSV synchronization |
| `/api/campaigns` | active and completed donation campaigns derived from Fabric |

### Simulated donor wallets

`data/donor_accounts.csv` is the live wallet dataset. Each row is one account,
so a donor can own only bKash, only Rocket, or any other subset of the four
platforms. The donor portal filters the payment-method list to those accounts
and shows their current balance. Email addresses are not stored in this dataset.
The donor enters a Gmail address for each donation, and the OTP is bound to that
Gmail address, donor, account, amount, and region. The API reserves the balance before invoking Fabric, confirms the
debit after a successful transaction, and restores it if Fabric rejects the
donation. Every wallet movement is appended to
`data/donor_transactions.csv` with before/after balances and Fabric status.

The editable seed workbook is `outputs/donor-wallets/donor_accounts.xlsx`.
The CSV remains the runtime source of truth after donations begin.

### Dynamic relief map

The homepage map is data-driven: it renders every region returned by
`/api/map/regions`; no district names or markers are embedded in the frontend.
Fabric determines which relief regions are active, while
`data/region_locations.json` keeps the canonical district name and coordinates
needed by Leaflet and Open-Meteo. Admins can create a new region from the Admin
Ledger page. The backend normalizes its ID, validates the coordinates against
Bangladesh's bounding box, creates the Fabric region, and then persists the
location metadata. The new marker appears on the next map refresh.

The initial dataset demonstrates five regions, but the visualization and live
feed do not impose a five-region limit.

The Leaflet viewport is constrained to Bangladesh and uses the local
`frontend/bangladesh-boundary.geojson` national outline (geoBoundaries, CC0).
Areas outside the country are masked, map tiles do not wrap around the world,
and the home control restores the full-country view. Selecting a marker updates
a separate, unclipped details panel beside the map on wide screens and below it
on smaller screens, keeping every Fuzzy-AHP factor and flood observation
readable without an oversized Leaflet popup.

### Volunteer CSV to live-map pipeline

The API watches `data/volunteer_entries.csv` every 15 seconds. Add one row per
beneficiary and save the file; the backend validates it, calculates the
Fuzzy-AHP vulnerability score, creates the region on Fabric when necessary,
registers the beneficiary, recalculates that region's 90% victim-pool
allocations, and exposes the result to the map automatically. The map refreshes
its data every 60 seconds, so no frontend code change is needed for new regions.

Required for every row:

- `Victim_ID`, `NID`, `Name`
- `Water_Depth_M`, `House_Damage_Pct`, `Household_Size`
- `Monthly_Income_BDT`, `Vulnerable_Members`, `RegionID`

For an existing Fabric region, the remaining location fields may be blank. For
a new region, also provide `RegionName`, `District`, `Division`, `Latitude`,
`Longitude`, and `Target_Fund_BDT`. Coordinates must be inside Bangladesh and
the target must be positive. Leave `Sync_Status`, score, allocation, and fraud
fields blank; the synchronizer fills them.

`Sync_Status` becomes `SYNCED`, `FAILED`, or `ALLOCATION_PENDING`. Correct a
failed row and set its status to `RETRY` to process it again. Saving a CSV while
it is locked by Excel can delay a cycle, so save and close it when possible.
The current watcher state is available at `/api/volunteer-sync/status`; an
authenticated administrator can also trigger it immediately with
`POST /api/volunteer-sync`.

The original NID is never written to the ledger or master dataset: the watcher
replaces it with a SHA-256 hash after a successful sync. Do not use invented
beneficiaries for live testing because Fabric records are immutable.

### Donation campaign lifecycle

Every Fabric relief region is also a public donation campaign. Its status is
calculated from ledger state: `ACTIVE` while collecting funds, `FUNDED` after
the target is reached, and `COMPLETED` after the region distribution is
finalized. The donor interface shows target progress, beneficiaries, donation
count, and recent append-only Fabric events. Completed campaigns automatically
move to Previous campaigns and remain available as an audit history. A region
created through the volunteer CSV pipeline therefore becomes a campaign
without adding frontend code.

Map marker colours represent the regional beneficiary vulnerability class—not
the live flood severity. Clicking a marker shows the mean Fuzzy-AHP score, its
five criterion memberships and weights, relief totals, and the separately
labelled live flood observations. If Fabric is stopped, the map explicitly
falls back to the reproducible registration dataset instead of remaining empty.

Environmental severity is calculated from real Copernicus GloFAS river
discharge and Open-Meteo rainfall. A successful snapshot is cached on disk for
24 hours, after which the next map request refreshes it. Adding or moving a
Fabric region invalidates the snapshot immediately so its coordinates reach
the upstream services without waiting 24 hours. The map displays both the
actual observation date and `updated X hours ago`; reloading the browser does
not falsely reset that age.

After regenerating the dataset, reset/re-register the demo Fabric ledger before
claiming that the new Fuzzy-AHP scores are on-chain; an existing ledger still
contains the scores submitted during its earlier registration run.

---

## 🆕 New Features (v2.1)

### Multi-Channel Architecture
- **donation-channel**: Dedicated to donation transactions (higher throughput)
- **relief-channel**: Dedicated to victim registration + distribution + multi-sig payments
- Parallel processing, workload segregation, improved scalability

### SMS Gateway (FREE - No Paid API)
- **Primary**: Email-to-SMS via Gmail SMTP (completely FREE)
  - Supports all Bangladesh operators (Grameenphone, Robi, Banglalink, Teletalk, Airtel)
  - Setup: Create Gmail, enable App Password, set `SMS_SENDER_EMAIL` and `SMS_SENDER_PASSWORD`
- **Fallback**: Simulation mode (logs to CSV for demo)
- OTP sent to donor mobile ✅
- Payment confirmation SMS to victims ✅
- Donation receipt SMS to donors ✅

### Performance Benchmarking
- Hyperledger Caliper configs in `benchmarks/`
- Scenarios: RegisterVictim, DonateToRegion, ProposeVictimPayment, ApprovePayment, ExecutePayment
- Target metrics: 50-100 TPS, ~2s endorsement latency

### Third Organization (Org3 = Bank)
- `network/org3/setup_org3.sh` — Adds Bank peer to network
- 3-org multi-sig approval ready (Govt + NGO + Bank)

---

## 🚀 How to Run (Complete Pipeline)

### 1. Setup Network
```powershell
# Start Fabric network
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/deploy_blockrelief.sh

# Add Org3 (Bank) — optional
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/network/org3/setup_org3.sh

# Setup multi-channel — optional
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/network/channels/create_channels.sh
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/network/channels/deploy_chaincode.sh
```

### 2. Register Beneficiaries
```powershell
python backend/register_all.py
```

### 3. Start API Server
```powershell
# Set SMS credentials (optional, for real SMS)
$env:SMS_SENDER_EMAIL = "your_email@gmail.com"
$env:SMS_SENDER_PASSWORD = "your_app_password"

python backend/fabric_api_v2.py
# Server: http://127.0.0.1:5001
```

### 4. Open Frontend
```powershell
explorer "E:\BlockRelief-Fabric\frontend\index_fabric.html"
```

### 5. Run Benchmarks (optional)
```bash
cd E:\BlockRelief-Fabric
caliper launch manager \
  --caliper-workspace . \
  --caliper-benchconfig benchmarks/caliper-benchconfig.yaml \
  --caliper-networkconfig benchmarks/fabric-network.yaml
```
