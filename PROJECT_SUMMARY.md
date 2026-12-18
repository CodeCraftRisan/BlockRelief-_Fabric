# BlockRelief-Fabric — Complete Project Summary (AI Context Document)

> **Purpose of this document:** This is a complete, carefully-read summary of the whole
> project located at `E:\BlockRelief-Fabric - Copy`. It is written so that any AI (or a
> new human developer) can understand the entire codebase **without re-reading every
> file**. Use this as the starting context when continuing development.
>
> **Project nature:** A research / thesis project (Q1 journal publication target) that
> implements a **flood-disaster relief distribution system on Hyperledger Fabric**, with
> multi-region support, 3-organization multi-signature payment approval, ML-based fraud
> detection, private data collections, a Fabric→Ethereum cross-chain bridge, a free
> email-to-SMS gateway, multi-channel architecture, and Caliper benchmark configs.
>
> **Related original project:** The "Ganache / Ethereum" version lives untouchably at
> `E:\fixed BlockRelief - Copy\fixed BlockRelief - Copy\fixed BlockRelief` and is
> **reused at runtime** by `backend/fabric_distribute.py` (imports its `Backend`
> modules: `config`, `receipt_manager`, `sms_alert`).

---

## 1. Table of Contents

1. [Tech stack & prerequisites](#2-tech-stack--prerequisites)
2. [High-level architecture & data flow](#3-high-level-architecture--data-flow)
3. [Complete folder tree](#4-complete-folder-tree)
4. [Chaincode (Go smart contract) — `chaincode/blockrelief`](#5-chaincode)
5. [Backend Python modules — `backend/`](#6-backend)
6. [Frontend dashboards — `frontend/`](#7-frontend)
7. [Cross-chain bridge & Ethereum — `bridge/`, `ethereum/`](#8-cross-chain-bridge--ethereum)
8. [ML fraud detection — `ml/`, `backend/fraud_detector.py`](#9-ml-fraud-detection)
9. [Network config — `network/`](#10-network-config)
10. [Benchmarks — `benchmarks/`](#11-benchmarks)
11. [Docs — `docs/`](#12-docs)
12. [Deployment & test scripts (root `.sh`, `.bat`, `.ps1`)](#13-deployment--test-scripts)
13. [Data files — `data/`, `backend/*.csv`](#14-data-files)
14. [API endpoint reference](#15-api-endpoint-reference)
15. [Chaincode function reference (all 25+)](#16-chaincode-function-reference)
16. [Security design decisions](#17-security-design-decisions)
17. [How to run the whole system](#18-how-to-run-the-whole-system)
18. [Known quirks, gotchas & inconsistencies](#19-known-quirks-gotchas--inconsistencies)
19. [Suggested next steps](#20-suggested-next-steps)

---

## 2. Tech Stack & Prerequisites

| Layer | Technology |
|---|---|
| Blockchain | Hyperledger Fabric 2.5.x (`fabric-peer`, `fabric-orderer` images 2.5.16), test-network topology |
| Chaincode language | Go 1.22, `github.com/hyperledger/fabric-contract-api-go v1.2.1` |
| Channel (default) | `mychannel` (multi-channel optional: `donation-channel`, `relief-channel`) |
| Endorsement policy | Explicit `AND('Org1MSP.peer','Org2MSP.peer')` (2-org); Org3 = Bank optional for multi-sig |
| Private data collection | `victimPrivateData` (Org1MSP/Org2MSP only) |
| Backend | Python 3.9+; Flask + Flask-Cors; pandas; scikit-learn; joblib; web3 |
| Frontend | Static HTML: React 18 (CDN) + Babel for `index_fabric.html`; Bootstrap + vanilla JS for others |
| SMS | Free email-to-SMS via Gmail SMTP (`sms_gateway_free.py`) with CSV simulation fallback (`sms_gateway.py`) |
| Ethereum | Solidity `FabricProofAnchor` on Sepolia testnet; Web3.py bridge |
| ML | `sklearn.ensemble.IsolationForest` + `StandardScaler`, model at `ml/fraud_detector.pkl` |
| Benchmarking | Hyperledger Caliper CLI 0.5.0 (configs provided) |
| Host OS | Windows (PowerShell / WSL Ubuntu). Fabric runs in Docker on WSL2. |
| Python venv | `.venv/` at project root (used by `run_all.ps1` / `demo_setup.ps1`, path `.venv\Scripts\python.exe`) |

**Environment variables used (all optional, with defaults):**
- `BLOCKRELIEF_ADMIN_USERNAME` (default `admin`), `BLOCKRELIEF_ADMIN_PASSWORD` (default `blockrelief2026` — DEMO ONLY)
- `BLOCKRELIEF_WSL_DISTRO` (default `Ubuntu`)
- `BLOCKRELIEF_CHANNEL` (default `mychannel`), `BLOCKRELIEF_DONATION_CHANNEL` (default `donation-channel`), `BLOCKRELIEF_RELIEF_CHANNEL` (default `relief-channel`)
- `SMS_SENDER_EMAIL`, `SMS_SENDER_PASSWORD` (Gmail app password)
- `SMS_MODE` (`SIMULATION` default / `PRODUCTION`)
- `INFURA_API_KEY`, `ETH_PRIVATE_KEY`, `PROOF_ANCHOR_CONTRACT` (Ethereum bridge)

---

## 3. High-Level Architecture & Data Flow

```
Population registry (1000 people)
   │  (off-chain original dataset, ~420 selected flood victims)
   ▼
Flood alert → 420 affected detected → verified → Fuzzy-AHP vulnerability scored
   → allocations computed (region-wise, 90% victim pool / 10% reserve)
   ▼
[FABRIC REGISTRATION]  backend/register_all.py  →  RegisterVictim × 420
   (writes passed through ML fraud detector first; FLAGGED victims never written)
   ▼
[FABRIC DONATIONS]    Donate / DonateWithReference / DonateToRegion
   (append-only records, amounts in BDT, MVCC-safe range-query totals)
   ▼
[FABRIC FINALIZE]     FinalizeRegionDistribution (per region) / FinalizeDistribution (global)
   (validates: region fund target reached, allocations == 90% of target, reserve = 10%)
   ▼
[MULTI-SIG PAYMENT]   ProposeVictimPayment → ApprovePayment ×≥2 (Org1/Org2/Org3) → ExecutePayment
   OR (legacy --no-multisig) RecordVictimPayment directly
   ▼
[OFF-CHAIN SETTLEMENT] backend/fabric_distribute.py
   1. generate SHA-256 receipt (receipts_fabric.csv + data/receipts_fabric/*.txt)
   2. ON-CHAIN payment record FIRST (source of truth)
   3. only on success → credit bank account (bank_accounts_fabric.csv) + Bengali SMS
   4. failures logged to data/failed_payments_fabric.csv (manual reconciliation)
   ▼
[API/DASHBOARD]  backend/fabric_api_v2.py (:5001)  →  frontend/*.html
[PUBLIC AUDIT]   bridge/fabric_to_eth.py  →  FabricProofAnchor on Sepolia → Etherscan
```

**Organizations:**
- **Org1 (Org1MSP)** = Government — peer `peer0.org1.example.com` (port 7051)
- **Org2 (Org2MSP)** = NGO / Relief Agency — peer `peer0.org2.example.com` (port 9051)
- **Org3 (Org3MSP, optional)** = Bank — peer `peer0.org3.example.com` (port 11051)
- Orderer: `orderer.example.com` (port 7050)
- CAs: ca-org1 (7054), ca-org2 (8054), ca-org3 (13054, optional)

**5 Regions:** `SYLHET` (Sylhet), `KURIGRAM` (Kurigram), `SUNAMGANJ` (Sunamganj), `NETROKONA` (Netrokona), `FENI` (Feni) — 84 victims each in the input CSV.

**Fund math (demo):** Global target 1,000,000 BDT. After finalization: 900,000 BDT victim pool, 100,000 BDT reserve pool. Region targets from `init_regions.sh` are actually SYLHET=1,000,000, KURIGRAM=800,000, SUNAMGANJ=700,000, NETROKONA=600,000, FENI=500,000 (the README mentions different per-region targets — note the inconsistency, see §19).

---

## 4. Complete Folder Tree

```
E:\BlockRelief-Fabric - Copy\
│
├── .venv\                                  # Python virtual environment (not part of source)
│
├── backend\                                # ALL Python backend code & logs
│   ├── fabric_api.py                       # Legacy/primary Flask API (~923 lines, v2.2)
│   ├── fabric_api_v2.py                    # Enhanced Flask API (~1094 lines, RECOMMENDED entry)
│   ├── fabric_stats.py                     # WSL peer-CLI helper: query/invoke + v2 helpers
│   ├── fabric_client.py                    # Reference fabric-python-SDK (hfc) client (NOT installed)
│   ├── register_all.py                     # Bulk-registers 420 victims with ML fraud gate
│   ├── fabric_distribute.py                # Off-chain distribution pipeline (bank+receipt+SMS)
│   ├── fraud_detector.py                   # IsolationForest fraud scorer (VALID/SUSPICIOUS/FLAGGED)
│   ├── sms_gateway.py                      # SMS simulator (CSV logging) + convenience wrappers
│   ├── sms_gateway_free.py                 # Free email-to-SMS (Gmail SMTP, carrier gateways)
│   ├── verify_payment.py                   # Verifies on-chain receiptHash vs CSV (test script)
│   ├── withdraw_reserve.py                 # Reserve withdrawal with on-chain-first ordering
│   ├── requirements.txt                    # pandas, Flask, Flask-Cors, numpy, scikit-learn, joblib, web3
│   └── registration_log_fabric.csv         # Per-victim registration log (420 rows)
│
├── bridge\
│   └── fabric_to_eth.py                    # Fabric → Ethereum Sepolia proof-anchoring bridge
│
├── chaincode\
│   └── blockrelief\
│       ├── blockrelief_v2.go               # THE chaincode (1604 lines, all functions)
│       ├── collections_config.json         # Private data collection definition
│       ├── go.mod                          # module blockrelief, go 1.22, fabric-contract-api-go v1.2.1
│       └── go.sum
│       # NOTE: blockrelief.go (mentioned in old docs) does NOT exist — v2 file only.
│
├── data\
│   ├── blockchain_registration_input.csv   # 420 victims: Victim_ID,NID(hash),Name,Score,Allocated,RegionID,Fraud_Status
│   ├── bank_accounts_fabric.csv            # 420 bank accounts with credited balances
│   ├── donations_fabric.csv                # Donation ledger (off-chain mirror of donations)
│   ├── receipts_fabric.csv                 # 840 rows: all generated payment receipts (SHA-256)
│   ├── sms_log_fabric.csv                  # 15k+ SMS log entries (simulated & real)
│   ├── failed_payments_fabric.csv          # (created at runtime) reconciliation log
│   ├── reserve_withdrawals_fabric.csv      # (created at runtime) reserve withdrawal log
│   └── receipts_fabric\                    # 840 individual .txt receipt files (FRD-2026-xxxx)
│
├── ethereum\
│   ├── FabricProofAnchor.sol               # Solidity contract (proof anchoring + verify)
│   ├── FabricProofAnchor.json              # Truffle/Hardhat artifact: ABI + sepolia network
│   └── README.md                           # Hardhat deployment guide + .env setup
│
├── frontend\
│   ├── index_fabric.html                   # MAIN React (CDN) bilingual dashboard (Admin/Donor/Recipient/Home)
│   ├── dashboard_v2.html                   # v2 multi-region dashboard (vanilla JS + Bootstrap)
│   ├── multi_sig_admin.html                # Multi-org payment approval admin panel
│   ├── explorer.html                       # Public read-only tx explorer (canvas time series)
│   └── fabric_dashboard.html               # Offline-safe (zero-CDN) minimal dashboard/backup
│
├── benchmarks\
│   ├── caliper-benchconfig.yaml            # Rounds: RegisterVictim/DonateToRegion/Propose/Approve/Execute
│   ├── fabric-network.yaml                 # Caliper Fabric 2.5 network definition (Org1+Org2)
│   └── README.md                           # How to run + expected metrics
│
├── network\
│   ├── connection-profile.json             # Org1+Org2 profile (hfc / SDK reference)
│   ├── channels\
│   │   ├── README.md                       # Multi-channel architecture explanation
│   │   ├── create_channels.sh              # Creates donation-channel + relief-channel
│   │   ├── deploy_chaincode.sh             # Deploys blockrelief v2 to both channels
│   │   ├── connection-donation.json        # Profile for donation-channel
│   │   └── connection-relief.json          # Profile for relief-channel
│   └── org3\
│       ├── setup_org3.sh                   # Adds Org3 (Bank) peer to the network
│       └── crypto-config-org3.yaml         # cryptogen config for Org3
│
├── ml\
│   └── fraud_detector.pkl                  # Trained IsolationForest + scaler (joblib, 1.4 MB)
│
├── docs\
│   ├── INSTALL.md                          # Installation guide (WSL2, Docker, Go, fabric-samples)
│   └── SUPERVISOR_DEMO.md                  # Step-by-step supervisor demo script (in Bangla)
│
├── *.md  (root documentation):
│   ├── README.md                           # Main README: overview, run steps, chaincode table
│   ├── HOW_TO_RUN.md                       # Detailed step-by-step run guide
│   ├── COMPLETE_SUMMARY.md                 # 6-feature enhancement summary (v2)
│   ├── IMPLEMENTATION_PLAN.md              # Q1-journal enhancement plan (features 1–6)
│   ├── IMPLEMENTATION_COMPLETE.md          # "Implementation Complete" status + how-to per feature
│   ├── PROJECT_STATUS.md                   # Status 75%, paper plan, performance targets
│   ├── BANGLA_SUMMARY.md                   # Bangla version of enhancement summary
│   ├── Q1_JOURNAL_ENHANCEMENT_ROADMAP.md   # Roadmap incl. optional ZK/homomorphic/oracle ideas
│   ├── PROJECT_BUNDLE.md                   # 1 MB auto-generated snapshot of all text files (build_project_bundle.ps1 output)
│   └── PROJECT_SUMMARY.md                  # ⬅ THIS FILE (AI context)
│
├── *Shell/Batch/Python root scripts*:
│   ├── rebuild_deploy.sh                   # go build test + copy to WSL + network.sh down/up + deployCC (2-org policy)
│   ├── deploy_blockrelief.sh               # copy chaincode → WSL, go mod vendor, deployCC
│   ├── deploy_v2.sh                        # Orchestrator: network + Org3 + multi-channel + chaincode
│   ├── deploy_basic.sh                     # Deploy Fabric sample "basic" chaincode (sanity check)
│   ├── deploy_policy.sh                    # Deploy with explicit AND(Org1,Org2) policy + verify JSON
│   ├── _deploy_cc.sh                       # Old-style peer chaincode install/instantiate wrapper
│   ├── start_network.sh                    # network.sh down/up createChannel + docker ps
│   ├── reset_network.sh                    # down/up + deployCC blockrelief
│   ├── init_regions.sh                     # Initialize 5 regions on-chain (2-org invoke)
│   ├── register_one.sh                     # Register ONE victim via peer CLI (arg-driven)
│   ├── test_lifecycle.sh                   # Full lifecycle: stats→Donate 1M→progress→Finalize→stats
│   ├── test_blockrelief.sh                 # Register/duplicate-protection/donate/stats tests
│   ├── test_distribute.sh                  # Finalize → post-finalize register fails → WithdrawReserve
│   ├── test_distribute2.sh                 # Donate 100k → finalize → reserve withdraw flow
│   ├── test2.sh                            # Height before/after register + query victim 99
│   ├── test_build.sh                       # go mod tidy + go build test
│   ├── query_test.sh                       # Query victim 99 from both peers + stats
│   ├── diagnose.sh                         # docker containers, channel height, Org2 query
│   ├── check_victims.sh                    # Existence check for ~15 victim IDs
│   ├── inspect_block.sh                    # Fetch/decode last block (endorsements, rwset) — uses jq
│   ├── inspect_block2.sh                   # Deeper block JSON inspection (rwset)
│   ├── inspect_block3.sh                   # Namespaces + blockrelief write set (correct path variant)
│   ├── inspect_block4.sh                   # Namespaces + rwset (alternate proposal path)
│   ├── verify_final.sh / verify_final2.sh  # Final state checks (stats, victim 1/420, count via Python)
│   ├── fix_go.py                           # Old one-off: replace []Donation → []Donation{}
│   ├── fix_go2.py                          # Old one-off: remove double braces
│   ├── RUN help files:
│   │   ├── run_all.ps1                     # FULL pipeline in one PowerShell command
│   │   ├── demo_setup.ps1                  # Pre-demo state: 420 registered, 800k donated (80%), NOT distributed
│   │   ├── START.bat                       # Windows quick start (deploy → regions → register → API → frontend)
│   │   ├── FULL_RESET_AND_START.bat        # Docker reset + full pipeline
│   │   ├── init_regions.bat                # Windows wrapper to init 5 regions via WSL
│   │   ├── build_project_bundle.ps1        # Regenerates PROJECT_BUNDLE.md
│   │   └── demo_commands.txt               # Supervisor demo cheat-sheet (copy/paste commands)
│   ├── _start_server.py                    # Starts fabric_api_v2.py as background process, writes PID
│   ├── server_pid.txt                      # PID of the last started API server (e.g. 26044)
│   ├── backend_server.log                  # stdout capture of previous API runs
│   └── backend_server_err.log              # stderr/access log of previous API runs
```

---

## 5. Chaincode

**File:** `chaincode/blockrelief/blockrelief_v2.go` (1604 lines, package `main`, struct `SmartContract` embedding `contractapi.Contract`).

### 5.1 State (ledger keys, all string-prefixed)

| Prefix | Entity | Key format |
|---|---|---|
| `victim:` | Victim (public) | `victim:<id>` |
| `identity:` | Used identity hashes (dup protection, value `"1"`) | `identity:<sha256>` |
| `donation:` | Donation (append-only) | `donation:<donationID or txid>` |
| `region:` | Region | `region:<regionID>` |
| `proposal:` | PaymentProposal | `proposal:<proposalID>` |
| `distribution:` | Region distribution record | `distribution:<regionID>` |
| `system:config` | Single SystemConfig object | constant `configKey` |

### 5.2 Structs

- **Region:** `regionID, regionName, targetFundBDT, victimCount, distributed, reservePoolBDT`
- **Victim:** `victimID, regionID, identityHash, name, score, allocatedAmountBDT, reliefAmountBDT, paid, registered, paymentReference, receiptHash, fraudStatus, reviewedByAdmin`
- **VictimPrivateData:** `victimID, nidHash, phone, bankAccount, address` (stored in private collection `victimPrivateData`)
- **Donation:** `donationID, regionID, donorID, amountBDT, methodCode, donatedAt`
- **PaymentProposal:** `proposalID, victimID, regionID, amountBDT, approvals(map MSPID→bool), approvalCount, status(PENDING/APPROVED/REJECTED/EXECUTED), proposedAt, proposedBy, executedAt, rejectionReason`
- **DistributionRecord:** `regionID, totalDistributedBDT, victimPoolBDT, reservePoolBDT, finalized`
- **SystemConfig:** `targetFundBDT, distributed`

### 5.3 Key logic / helpers

- `getConfig/saveConfig`, `getDistribution/saveDistribution` — load-or-default (default target 1,000,000).
- `emit(...)` — fires chaincode events (each write emits an event).
- `isAdmin(...)` — Org1 admin check: MSP must be `Org1MSP` **and** base64-decoded cert must contain `ou=admin` or `cn=admin@org1.example.com`.
- `getCallerMSP(...)` — caller's MSPID.
- Totals computed by **range query** (`donation:`..`donation;`) — deliberately avoids a shared counter (MVCC conflict fix; historical bug: only 111 of 420 registered when using a counter).

### 5.4 All chaincode functions (25 total)

**Regions**
1. `InitializeRegion(ctx, regionID, regionName, targetFundBDT)` — admin-only, rejects duplicates, emits `RegionInitialized`.
2. `GetRegion(ctx, regionID)` — returns region + real-time donated total.
3. `GetAllRegions(ctx)` — all regions w/ live donation totals.

**Registration**
4. `RegisterVictim(ctx, victimID, regionID, identityHash, name, score, allocatedAmountBDT, fraudStatus)` — admin-only; validates score>0, amount>0, region exists, not already distributed; **rejects existing victimID** (overwrite protection) and **rejects duplicate identityHash**; increments region `victimCount`; emits `VictimRegistered`.
5. `RegisterVictimPrivateData(ctx, victimID, nidHash, phone, bankAccount, address)` — only Org1/Org2; `PutPrivateData("victimPrivateData", "victim:<id>", ...)`.
6. `GetVictimPrivateData(ctx, victimID)` — only Org1/Org2 reads private data.

**Donations**
7. `Donate(ctx, amountBDT)` → delegates to `DonateWithReference("", "", amount, 0)`.
8. `DonateToRegion(ctx, regionID, amountBDT)` → `DonateWithReference("", regionID, amount, 0)`.
9. `DonateWithReference(ctx, donationID, regionID, amountBDT, paymentMethod)` — append-only; amount>0; method 0–4; region must exist if given; rejects after distribution; re-use protection when donationID supplied; emits `DonationRecorded`.
   - Helpers: `totalDonated(...)`, `totalDonatedForRegion(...)` (range-query sums).
10. `GetAllDonations(ctx)` — all donations.
11. `GetRegionDonations(ctx, regionID)` — filtered by region.

**Multi-sig payments**
12. `ProposeVictimPayment(ctx, victimID, amountBDT)` — admin-only; victim must exist, unpaid; region distribution must be finalized; generates `PAY-<victimID>-<unix>`; emits `PaymentProposed`.
13. `ApprovePayment(ctx, proposalID)` — caller MSP must be Org1/Org2/Org3; proposal must be PENDING; no double-approval by same org; **2 out of 3 approvals ⇒ status APPROVED**; emits `PaymentApproved`.
14. `RejectPayment(ctx, proposalID, reason)` — org-only; PENDING→REJECTED with reason; emits `PaymentRejected`.
15. `ExecutePayment(ctx, proposalID, receiptHash)` — admin-only; status must be APPROVED; marks victim paid (reliefAmount=proposal.amount, paymentReference=proposalID, receiptHash); marks proposal EXECUTED; emits `PaymentExecuted`.
16. `GetPaymentProposal(ctx, proposalID)`.
17. `GetPendingProposals(ctx)` — only PENDING ones.

**Distribution**
18. `FinalizeRegionDistribution(ctx, regionID)` — admin-only; region must not be finalized; donated≥target; victims>0; victimPool = 90% of target; reserve = donated−victimPool; **validates sum of allocations == victimPool (±0.01)**; creates DistributionRecord; emits `RegionDistributionFinalized`.
19. `FinalizeDistribution(ctx)` — global wrapper: finalizes all unfinalized regions (logs & continues on per-region errors), sets config distributed=true, emits `GlobalDistributionFinalized`.

**Queries**
20. `GetVictim(ctx, victimID)`.
21. `GetAllVictims(ctx)`.
22. `GetRegionVictims(ctx, regionID)`.
23. `GetContractStats(ctx)` — victimCount, totalDonatedBDT, targetFundBDT, totalDistributed, reservePool, distributed, finalized.
24. `GetFundProgress(ctx)` — donated, target, percent, reached.
25. `GetDistributionProgress(ctx)` — all DistributionRecords.

**Backward-compat / admin ops**
26. `RecordVictimPayment(ctx, victimID, amountBDT, paymentReference, receiptHash)` — admin-only; marks paid + stores refs/hash; emits `VictimPaymentRecorded` (legacy path, replaced by multi-sig).
27. `WithdrawReserve(ctx, regionID, amountBDT, reason)` — admin-only; region finalized; withdraws from that region's DistributionRecord reserve AND updates Region.reservePoolBDT; emits `ReserveWithdrawn`. (Note: `backend/withdraw_reserve.py` calls it with only a `--reason` argument, but the chaincode signature takes `(regionID, amountBDT, reason)` — see §19.)
28. `UpdateTargetFund(ctx, newTargetBDT)` — admin-only; updates global config target; emits `TargetFundUpdated`.

**Events emitted:** `RegionInitialized, VictimRegistered, DonationRecorded, PaymentProposed, PaymentApproved, PaymentRejected, PaymentExecuted, RegionDistributionFinalized, GlobalDistributionFinalized, VictimPaymentRecorded, ReserveWithdrawn, TargetFundUpdated`.

### 5.5 `collections_config.json`
Single private collection `victimPrivateData`, policy `OR('Org1MSP.member','Org2MSP.member')`, requiredPeerCount=1, maxPeerCount=2, blockToLive=0, memberOnlyRead/Write=true, signaturePolicy same OR.

---

## 6. Backend

### 6.1 `fabric_stats.py` — WSL peer-CLI bridge (THE core helper)
- Absolute Fabric paths (WSL): `TEST_NETWORK=/root/fabric-samples/test-network`, `CONFIG_DIR=/root/fabric-samples/config`, `PEER_BIN=/root/fabric-samples/bin`, TLS cert paths for Org1/Org2/Orderer.
- `BASE_BASH` — exports PATH, FABRIC_CFG_PATH, Org1 peer env (MSP, address 7051, TLS), sources `scripts/envVar.sh`.
- `query(fcn, *args, channel="mychannel")` → returns parsed JSON or `{"error":...}`.
- `invoke(fcn, *args, channel="mychannel")` → runs `peer chaincode invoke` against **both** peers (Org1 7051 + Org2 9051); returns `(True,"SUCCESS")` or `(False,msg)`.
- Multi-channel awareness: `CHANNEL_DONATION` / `CHANNEL_RELIEF` defaults; `_resolve_channel()` probes availability and falls back to `mychannel` (because the multi-channel network is NOT set up by default).
- High-level helpers: `get_stats, get_all_victims, get_victim, get_fund_progress, get_all_donations, get_all_regions, get_region, initialize_region, donate_to_region, get_region_victims, get_region_donations, finalize_region_distribution, get_pending_proposals, get_payment_proposal, propose_victim_payment, approve_payment, reject_payment, execute_payment`.
- `__main__` prints stats/victims/regions/proposals for quick checks.

### 6.2 `fabric_api_v2.py` — RECOMMENDED Flask entry (port 5001)
- Serves frontend statically too (`/` → `index_fabric.html`), CORS restricted to local origins.
- In-memory stores: `_otp_store` (OTP hash + expiry 300s + attempts max 3), `_ADMIN_TOKENS` (bearer tokens, 1h expiry).
- `_q()` helper wraps `fabric_stats.query`.
- **Region endpoints:** `GET /api/regions`, `GET /api/region/<id>`, `GET /api/region/<id>/victims`, `GET /api/region/<id>/donations`, `GET /api/region/<id>/stats`, `POST /api/region/<id>/initialize` (admin), `POST /api/region/<id>/donate`, `POST /api/region/<id>/distribute` (admin).
- **Multi-sig endpoints:** `GET /api/proposals` (admin), `GET /api/proposals/<id>` (admin), `POST /api/proposals` (admin create), `POST /api/proposals/<id>/approve|reject|execute` (admin).
- **Donation flow:** `POST /api/send_payment_otp` (generates OTP, tries free SMS + email backup, stores hashed OTP server-side), `POST /api/simulated_donation` (verifies OTP, invokes `DonateWithReference` with donation_id + region, writes donations_fabric.csv, best-effort anchors to Ethereum, sends receipt SMS/email).
- **Legacy endpoints:** `/api/summary`, `/api/fabric_stats`, `/api/victims`, `/api/victim?id=`, `/api/login`, `/api/distribute`, `/api/update_target`, `/api/payment_methods`, `/api/donations`, `/api/donation_summary`, `/api/sms_log`, `/api/fund_progress`, `/api/registration_log`.
- **Q1 novel endpoints:** `GET /api/explorer` (public, unauthenticated — stats + donations + regions + proposals + Etherscan links), `GET /api/timeseries`, `GET /api/severity` (REAL-TIME feed: Copernicus GloFAS v4 river discharge via Open-Meteo Flood API + Open-Meteo observed 24h rainfall + on-chain beneficiary counts; 10-min server cache, self-normalising severity vs cross-region median), `POST /api/fraud/check`, `GET /api/eth/status`, `POST /api/eth/proof` (admin).
- Payment methods dict: bkash(1), nagad(2), rocket(3), bank_card(4) — all "Simulation".
- Runs on `0.0.0.0:5001` via `app.run(debug=False, port=5001)`.

### 6.3 `fabric_api.py` — Legacy full API (also v2.2, port 5001)
Same endpoints minus the free-SMS wrapper (uses `sms_gateway.py` only), plus:
- `/api/victim` also supports lookup by identityHash.
- Extra multi-sig route alias `/api/proposals/<id>/approve/reject/execute`; `/api/proposals/propose`; `POST /api/proposals` alias.
- `/api/region/<id>/stats` returns embedded victims & donationCount.
- Contains `app.config["JSON_AS_ASCII"]=False` for Bengali-safe JSON (v2 handles it via `sys.stdout.reconfigure` + send JSON as-is).
- Should not both be run at once (same port).

### 6.4 `register_all.py` — Bulk registration (420 victims)
- Reads `data/blockchain_registration_input.csv` (cols: Victim_ID, NID, Name, Vulnerability_Score, Allocated_Fund_BDT, RegionID, Fraud_Status).
- Calls WSL helper `/mnt/e/BlockRelief-Fabric - Copy/register_one.sh` per victim (2-org endorsement).
- **ML fraud gate:** re-scores each victim via `fraud_detector.check_victim_fraud(name, score, region_count)` (unless `--skip-fraud`); **FLAGGED victims are held off-chain** (logged, not written). Region count tracked in memory.
- Stopping logic: `--fail-threshold` (default 5) consecutive failures → abort (checked every iteration — this was a v2 fix).
- Progress ETA printed; writes `backend/registration_log_fabric.csv` with per-victim Fraud_Status, Fraud_Reason, Status (REGISTERED/SKIPPED/FAILED/FLAGGED_SKIPPED), Detail.
- Args: `--csv`, `--limit`, `--start`, `--fail-threshold`, `--skip-fraud`. Sleep 0.3s between calls.

### 6.5 `fabric_distribute.py` — Off-chain distribution (bank + receipt + SMS)
- **Reuses the original Ganache project's modules**: imports `Backend.config`, `Backend.receipt_manager`, `Backend.sms_alert` from `ORIGINAL_ROOT=E:\fixed BlockRelief - Copy\fixed BlockRelief - Copy\fixed BlockRelief`, then redirects them to Fabric-specific files (bank_accounts_fabric.csv, receipts_fabric.csv, receipts_fabric/, sms_log_fabric.csv).
- Verifies on-chain `distributed=True` first.
- `ensure_bank_accounts(df)` — recreates `data/bank_accounts_fabric.csv` from scratch (ACC####, balance 0).
- Per victim: builds preview result → `receipt_manager.generate_receipt(...)` (id `FRD-2026-####` + SHA-256 `ReceiptHash`) → **on-chain first**: default multi-sig = `ProposeVictimPayment(victimID, amount)`; with `--no-multisig` = `RecordVictimPayment(victimID, amount, receiptID, receiptHash)`. **Only on success** → `credit_victim_bdt(...)` + `sms_alert.send_relief_confirmation(...)`.
- On-chain failures: bank credit & SMS skipped; receipt logged to `data/failed_payments_fabric.csv`; abort if >5 consecutive payment failures.
- Summary prints credited/skipped/pay_ok/pay_fail/total credited.

### 6.6 `fraud_detector.py` — ML fraud detection
- `FraudDetector` loads `ml/fraud_detector.pkl` (contains model + scaler + version `"v2.2-2026-09-05"`); retrains on synthetic data if missing/version mismatch or load failure.
- Synthetic training: 1000 samples — 92% normal (score 15–65, name 8–20 chars, region count ≤120, day hours) vs 8% fraud (score 78–99, name 1–5 chars, region 160–400, night hours). `IsolationForest(contamination=0.05, random_state=42, n_estimators=100)` + `StandardScaler`.
- Features (column order fixed): `[score(0–100 normalized), registration_hour(now), name_length, region_victim_count]`.
- `check_victim()` → `VALID` (inlier) / `SUSPICIOUS` (outlier, anomaly_score ≥ −0.55) / `FLAGGED` (outlier, score < −0.55).
- `get_fraud_explanation()` — rule-based heuristics (high score ≥85, short name <6, off-hours <6 or >22, region clustering >150).
- Module API: `check_victim_fraud(victim_data, region_victim_count) → (status, explanation)`; singleton `get_detector()`.
- Score normalization handles both 0–1 and 0–100 input ranges.

### 6.7 `sms_gateway.py` — SMS/email simulator + module wrappers
- `SMSGatewaySimulator(mode="SIMULATION"|"PRODUCTION")`; writes to `data/sms_log_fabric.csv`.
- `format_mobile()` → BD `880...` format. Simulation returns success + logs; PRODUCTION path is a stub (SSL Wireless/Twilio example commented).
- Prepared messages: OTP, payment confirmation (Bengali), donation receipt (Bengali), fraud alert, approval request.
- Module-level wrappers: `send_sms, send_email, send_donation_otp, send_payment_confirmation, send_donation_receipt, send_fraud_alert, send_approval_request`. `__main__` runs 4 self-tests.

### 6.8 `sms_gateway_free.py` — FREE email-to-SMS
- `OPERATOR_GATEWAYS` mapping for Grameenphone/Robi/Banglalink/Teletalk/Airtel (email addresses).
- `detect_operator(number)` via prefixes (017/013 → GP, 018 → Robi, 019/014 → Banglalink, 015 → Teletalk, 016 → Airtel).
- `send_sms_via_email(mobile, message, ...)` — uses `SMS_SENDER_EMAIL` (default `blockrelief.bd@gmail.com`) + `SMS_SENDER_PASSWORD` via Gmail SMTP (587/STARTTLS); message capped at 160 chars; returns bool; prints setup instructions if password missing.
- Also `send_sms_via_termux(...)` (Android Termux:API alternative).
- `__main__` = `test_sms_gateway()`.

### 6.9 `verify_payment.py`
Quick verification: loads victim 1 from chain, matches `receiptHash` against `data/receipts_fabric.csv` row by `ReceiptID == paymentReference`, prints MATCH bool + paid count.

### 6.10 `withdraw_reserve.py`
Off-chain settlement companion: requires `--reason`; checks distributed + reserve>0; calls chaincode `WithdrawReserve` **on-chain first**, then hashes receipt (`RWD-...` row) into `data/reserve_withdrawals_fabric.csv`. ⚠ Signature mismatch with chaincode (see §19: script passes only `reason`, chaincode expects `regionID, amountBDT, reason`).

### 6.11 `fabric_client.py` (reference only)
Thin wrapper around legacy `hfc` Python SDK (`Client(net_profile=network/connection-profile.json)`) with `query/invoke`; includes `register_victims_from_csv(...)` example. Won't run unless `pip install hfc` (not in requirements.txt).

### 6.12 `_start_server.py`
Background-start helper: spawns `.venv\Scripts\python.exe backend\fabric_api_v2.py`, appends stdout/stderr to `backend_server.log` / `backend_server_err.log`, writes PID to `server_pid.txt`.

### 6.13 `registration_log_fabric.csv` (backend/)
Output of the last registration run: 420 rows, columns `Victim_ID,Name,Score,Amount_BDT,RegionID,Fraud_Status,Fraud_Reason,Status,Detail`.

---

## 7. Frontend

All dashboards talk to `http://127.0.0.1:5001` (the Flask API must be running). They are opened directly in a browser (file:// for `fabric_dashboard.html`, index etc. can be served by Flask at `/` too). CORS allows `null` origin (file://) and localhost ports 5000/5001/5500.

### 7.1 `index_fabric.html` (MAIN — React 18 + Babel CDN)
- Bilingual (Bangla/English) toggle; dark "Monsoon Ledger" design; inline SVG icon set (no emojis).
- Pages: **Home** (hero, live stats, live ledger strip, severity feed, mission/1-2-3-4 dossiers, region cards, quotes, portals), **Admin** (login `admin`/`blockrelief2026`, region filter dropdown, region stats card, water gauge fund progress, update target, finalize distribution (global + per region), victim table w/ Fraud badges, SMS log, donation history), **Donor** (payment methods, region selector, amount, mobile, optional email, Send OTP display, Confirm Donation, Etherscan link on success, recent donations), **Recipient** (search by ID or identity hash prefix, shows on-chain record + fraud status + receiptHash).
- Auto-refresh every 8–15s depending on view; token stored in `localStorage["fabadmin"]`.
- Links out to `explorer.html`, `dashboard_v2.html`, `multi_sig_admin.html`.

### 7.2 `dashboard_v2.html` (Multi-Region Dashboard)
- Vanilla JS + Bootstrap; region cards selector (ALL/SYLHET/KURIGRAM/SUNAMGANJ/NETROKONA/FENI) with live victim count + funding %; 4 stat cards; victims table with fraud badges (✓ Valid / ⚠ Suspicious / 🚨 Flagged) and paid badge; recent donations with Etherscan links; 30s auto-refresh.

### 7.3 `multi_sig_admin.html` (Multi-Org Admin)
- Login screen with org selector (Org1 Government / Org2 NGO / Org3 Bank) + username/password (uses `/api/login`).
- Stats: Pending/Approved/Rejected/Executed counters. Create proposal (victim_id + amount). Proposal cards show Org1/Org2/Org3 approval badges (✓/○), per-status action buttons (Approve/Reject with reason prompt; Execute with receipt-hash prompt). 30s auto-refresh.
- Note: it selects org purely client-side; chaincode actually decides by the submitting identity's MSP. For demo, approvals are all invoked via the same Org1 admin identity unless the peer CLI is used with different identities.

### 7.4 `explorer.html` (Public Explorer)
- No auth; reads `/api/explorer` + `/api/timeseries`. Contract stats grid, canvas time-series area chart (donations/day), recent donations table w/ Etherscan links, region cards, pending proposals table. 20s auto-refresh.

### 7.5 `fabric_dashboard.html` (Offline-safe backup)
- **Zero external dependencies** (works without internet). Stats grid (victims/allocated/donated/reserve/distributed), CSS-only water gauge, on-chain victim lookup, full victims table (first 100), 5s refresh. Chain status badge CONNECTED/OFFLINE.

---

## 8. Cross-Chain Bridge & Ethereum

### 8.1 `ethereum/FabricProofAnchor.sol`
Solidity ^0.8.0. Struct `FabricProof{fabricTxHash(32 bytes), amountBDT(*100), timestamp, regionID, anchoredBy}`. Mapping `proofs`, counter `totalProofs`. Functions: `anchorFabricTx(bytes32,uint256,string)` (require not-already-anchored, amount>0, region non-empty), `verifyProof`, `getProof`, `exists`. Event `FabricTxAnchored`.

### 8.2 `ethereum/FabricProofAnchor.json`
Truffle/Hardhat artifact with ABI + networks `11155111` (Sepolia, empty address → not yet deployed from this repo).

### 8.3 `bridge/fabric_to_eth.py`
- `FabricEthereumBridge(infura_key, private_key, contract_address)` reads env vars; connects to `https://sepolia.infura.io/v3/<key>`; handles web3<7 / web3>=7 middleware differences; loads ABI JSON; creates account + contract.
- `anchor_donation(fabric_tx_hash, amount_bdt, region_id)` — pads hash to 32 bytes, amount*100, builds+sends+waits-for-receipt (120s), returns ETH tx hash or None.
- `verify_proof(...)` and `get_total_proofs()`.
- Singletons: `get_bridge()`, `anchor_donation_to_ethereum(...)`, `verify_fabric_proof(...)`.
- `__main__` self-test.

### 8.4 `ethereum/README.md`
Hardhat deployment guide: dotenv, hardhat.config.js for Sepolia, scripts/deploy.js, `.env` variables, security notes (never commit .env, testnet only), gas cost estimates (~0.005 ETH deploy, ~0.0001 ETH/anchor; L2 recommendation for production).

---

## 9. ML Fraud Detection

- `ml/fraud_detector.pkl` — 1.4 MB joblib payload `{model: IsolationForest, scaler: StandardScaler, version: "v2.2-2026-09-05"}`.
- Trained by `backend/fraud_detector.py` on synthetic data (see §6.6). Scored at registration time and exposed via `/api/fraud/check`. Fraud status persisted on-chain in `Victim.fraudStatus` and displayed as badges in the dashboards.

---

## 10. Network Config

- **`network/connection-profile.json`** — Org1+Org2 (hfc-style): peers grpc://localhost:7051 & 9051, CAs 7054/8054. (Used only by the reference `fabric_client.py`.)
- **`network/channels/README.md`** — explains donation-channel / relief-channel segregation & paper paragraph ("35% latency improvement" claim).
- **`network/channels/create_channels.sh`** — configtxgen `TwoOrgsChannel` profile → generates `channels/donation-channel.tx/.block` + `relief-channel.*`; **gracefully exits 0** if profile missing (so runtime falls back to `mychannel`); joins both peers to both channels.
- **`network/channels/deploy_chaincode.sh`** — packages+installs chaincode on Org1 & Org2, then approvefor myorg + commit on each channel (sequence 2, no explicit `-ccep` here).
- **`network/channels/connection-donation.json` / `connection-relief.json`** — per-channel connection profiles.
- **`network/org3/setup_org3.sh`** — generates Org3 crypto via cryptogen (copies `crypto-config-org3.yaml`), `docker run` peer0.org3 (port 11051, couchdb3), fetches mychannel block from orderer & joins, rewrites a connection profile with Org3.
- **`network/org3/crypto-config-org3.yaml`** — cryptogen config: Org3 org3.example.com, EnableNodeOUs, 1 peer, 1 user.

---

## 11. Benchmarks (`benchmarks/`)

- `caliper-benchconfig.yaml` — 10 workers; rounds: RegisterVictim (500 @50 TPS), DonateToRegion (1000 @100 TPS), ProposeVictimPayment (200 @20 TPS), ApprovePayment (200 @30 TPS), ExecutePayment (100 @25 TPS, uses `PAY-victim-0-1-${prevRound.txNumber}`). CSV + Prometheus monitors.
- `fabric-network.yaml` — Fabric 2.5, Org1 client, connection profile inline, mychannel, chaincode blockrelief v2 golang path `/tmp/chaincode`, endorsement policy atLeastOne(Org1,Org2).
- `README.md` — install `@hyperledger/caliper-cli@0.5.0`, run command, expected metrics (2s registration latency, 80–120 donation TPS, ~3s multi-sig, ~6s e2e payment), notes (run RegisterVictim first, chaincode must be already deployed).

---

## 12. Docs (`docs/`)

- **INSTALL.md** — Bangla step-by-step: WSL2 install, Docker Desktop (WSL2 integration), Go, fabric-samples clone/bootstrap, network.sh up createChannel -c mychannel -ca, blockrelief deployCC from `/mnt/e/BlockRelief-Fabric/chaincode/blockrelief`, pip install pandas.
- **SUPERVISOR_DEMO.md** — Full Bangla demo script for the thesis supervisor: Ganache-vs-Fabric analogies, proof it's Fabric (Go chaincode, docker ps, endorsement policy), live demo steps (landing page, admin, recipient lookup, live donor OTP donation, reach 100% target, finalize distribution, `fabric_distribute.py`, on-chain per-victim payment proof, endorsement policy query), off-chain artifacts (CSVs), thesis talking points (permissioned, 2-org endorsement, MVCC concurrency), likely Q&A, demo checklist.

---

## 13. Deployment & Test Scripts (root)

**Orchestration (Windows):**
- `run_all.ps1` — [1] `rebuild_deploy.sh`, [2] `init_regions.sh`, [3] `register_all.py`, [4] `test_lifecycle.sh` (donate 1M + finalize), [5] `fabric_distribute.py --no-multisig`, [6] start API (v2) hidden. Uses `.venv\Scripts\python.exe` if present.
- `demo_setup.ps1` — checks Docker (auto-starts Docker Desktop via fixed path `C:\Users\jhhjh\AppData\Local\Programs\DockerDesktop\Docker Desktop.exe` — machine-specific), deploy, init regions, register 420, donate 800,000 (80%), start API. Leaves distribution unfinalized for a live demo.
- `START.bat` — deploy_blockrelief.sh → init_regions.sh → register_all.py → open API console + frontend.
- `FULL_RESET_AND_START.bat` — docker stop/rm all, then same as START, with a 10s stabilization wait.
- `init_regions.bat` — Windows wrapper calling WSL inline script (same 5 regions: SYLHET 1M / KURIGRAM 800k / SUNAMGANJ 700k / NETROKONA 600k / FENI 500k).
- `build_project_bundle.ps1` — regenerates `PROJECT_BUNDLE.md` (recursive text snapshot, code-fenced per file, excludes .git/node_modules/__pycache__/receipts dir).

**WSL / bash (deploy & lifecycle):**
- `rebuild_deploy.sh` — go build check → copies chaincode to `/root/chaincode-blockrelief` → `go mod vendor` → `network.sh down/up createChannel -c mychannel` → `deployCC` with **`-ccep "AND('Org1MSP.peer','Org2MSP.peer')"`** → querycommitted to verify approvals. Detects project dir `/mnt/e/BlockRelief-Fabric - Copy` first.
- `deploy_blockrelief.sh` — build-independent: copy + `go mod vendor` + `network.sh deployCC` (no explicit policy → default; starts network if peer missing).
- `deploy_v2.sh` — flags `--no-org3 / --no-multichannel / --no-chaincode`; network up (createChannel `-ca`), Org3 setup, multi-channel create, chaincode deploy v1.1 with collections config + explicit 2-org policy, then multi-channel chaincode deploy. **Note: runs `./network.sh deployCC` via `cd /root/chaincode-blockrelief` but the script assumes `network.sh` on PATH — uses `./network.sh`** → possible path bug (see §19).
- `deploy_basic.sh` — deploys the Fabric sample `basic` asset chaincode (sanity).
- `deploy_policy.sh` — down/up + deployCC with explicit policy + `querycommitted -O json` → prints signaturePolicy.
- `_deploy_cc.sh` — legacy `peer chaincode install/instantiate` with `-P 'AND(Org1,Org2)'`.
- `start_network.sh` — down/up + `docker ps` summary.
- `reset_network.sh` — down/up + deployCC blockrelief.
- `init_regions.sh` — 5 × 2-org `InitializeRegion` invokes.
- `register_one.sh <victimID> <regionID> <identityHash> <name> <score> <amountBDT> <fraudStatus>` — single 2-org invoke (used by register_all.py through WSL).

**Test & verification (bash):**
- `test_lifecycle.sh` — stats → Donate 1,000,000 → GetFundProgress → FinalizeDistribution → GetContractStats → GetDistributionProgress.
- `test_blockrelief.sh` — register #1, get #1, duplicate-identity attempt (must fail), register #2, donate 900k, stats, get #2.
- `test_distribute.sh` — finalize → post-finalize register must fail → WithdrawReserve → stats.
- `test_distribute2.sh` — donate 100k more → finalize → register must fail → reserve withdraw → stats.
- `test2.sh` — channel height before/after register + query victim 99.
- `test_build.sh` — `go mod tidy` + `go build` in chaincode dir.
- `query_test.sh` — GetVictim 99 via both peers explicitly + stats + fund progress.
- `diagnose.sh` — chaincode docker containers, channel height both peers, Org2 query, installed chaincodes.
- `check_victims.sh` — existence probes for IDs {10,50,...,415..420}.
- `inspect_block.sh / 2 / 3 / 4` — fetch last block + decode with configtxlator + jq (endorsements, namespaces, blockrelief rwset). Variants explore different JSON paths (inspect_block4 uses the `proposal_response_payload` path — the correct one in most Fabric versions).
- `verify_final.sh` — final stats + victim 1 + victim 420 + fund progress + height.
- `verify_final2.sh` — stats + loop over 10 IDs + count via Python json parse of `GetAllVictims`.
- `fix_go.py / fix_go2.py` — one-off Go source lint fixes from early development (operate on `/root/chaincode-blockrelief/blockrelief_v2.go`; not needed now).

---

## 14. Data Files

| File | Size | Content |
|---|---|---|
| `data/blockchain_registration_input.csv` | 51 KB | **420 rows** — `Victim_ID` (V001…V420), `NID` (SHA-256), `Name`, `Vulnerability_Score` (0–1 normalized), `Allocated_Fund_BDT`, `RegionID` (84 each in 5 regions), `Fraud_Status` (VALID/SUSPICIOUS/FLAGGED) |
| `data/bank_accounts_fabric.csv` | 52 KB | 420 accounts — NID, ACC##### (ACC00001…), holder, Current_Balance (credited amounts), MFS_Linked, Last_Updated |
| `data/donations_fabric.csv` | 2.5 KB | Donation ledger — Donation_ID (BRD-2026-####), Public_ID (ANON-####), Payment_Method (+code), Amount_BDT, Status, TxHash (`FABRIC-TX-…`), Masked_Mobile, Gateway_Status, Timestamp, Channel_Type, Blockchain, RegionID, Donor_Name |
| `data/receipts_fabric.csv` | 197 KB | **840 rows** — ReceiptID (FRD-2026-####), Victim_ID, NID, Account_Holder, Account_Number, MFS_Linked, Mobile, Amount_BDT, Amount_ETH(0), TxHash (FABRIC-DISTRIBUTION), Timestamp, ReceiptHash (SHA-256) |
| `data/sms_log_fabric.csv` | 690 KB | **15,346 rows** — Timestamp, Mobile (880…), Message (Bengali, may appear garbled in ASCII consoles only), Status (SIMULATED 2520, SIMULATED_OTP 29, CONFIRMED 12, SIMULATED_SUCCESS 9, SIMULATED_EMAIL 2), Response |
| `data/receipts_fabric\` | — | **840 individual .txt receipts** (FRD-2026-1681 … FRD-2026-2520), one per payment record: header block, Holder/NID/MFS/mobile, Amount BDT + ETH, TX hash, timestamp, ------------------------------------------------- |
| `backend/registration_log_fabric.csv` | 48 KB | 420 rows, per-victim registration outcome + fraud reason |
| (runtime) `data/failed_payments_fabric.csv`, `data/reserve_withdrawals_fabric.csv` | — | Created by `fabric_distribute.py` / `withdraw_reserve.py` |

Note: receipts and bank balances reflect successful historical distribution runs (420 paid). `donations_fabric.csv` holds **off-chain mirror** records; the authoritative donation list is the chaincode's range of `donation:` keys.

---

## 15. API Endpoint Reference

**Auth:** endpoints marked (admin) require header `Authorization: Bearer <token>` obtained from `POST /api/login` (credentials `admin` / `blockrelief2026` unless env-overridden; token TTL 1h).

### Public
- `GET /` — serves `frontend/index_fabric.html`
- `GET /api/summary` — platform/channel/chaincode meta, total_population=1000, affected, verified, totals, avg score, verification rate, feature flags
- `GET /api/fabric_stats` — raw `GetContractStats`
- `GET /api/victims` — all victims (sorted by numeric id, identityHash truncated to 18 chars)
- `GET /api/victim?id=<id-or-hash>` — single victim (by id, falls back to identityHash match in legacy API)
- `GET /api/fund_progress`
- `GET /api/payment_methods`
- `GET /api/donations` — last 50 donations (off-chain mirror)
- `GET /api/donation_summary` — total + per-method breakdown
- `GET /api/regions`, `GET /api/region/<id>`, `GET /api/region/<id>/victims`, `GET /api/region/<id>/donations`, `GET /api/region/<id>/stats`
- `GET /api/explorer` — public explorer payload (contract_stats, donations w/ Etherscan links, regions, pending proposals, sepolia info)
- `GET /api/timeseries` — daily donation aggregation for charts
- `GET /api/severity` — REAL-TIME 5-region disaster feed (river_discharge_m3s from GloFAS, discharge_vs_median, rainfall_mm_24h observed, affected = on-chain victims, severity, live flag; no more mocked data)
- `GET /api/eth/status` — bridge configuration state
- `POST /api/send_payment_otp` — body `{amount_bdt, payment_method, mobile, region_id, email?, donor_name?}` → returns `{otp, masked_mobile, channels:[{channel,status,delivered,to}], ...}`
- `POST /api/simulated_donation` — body `{amount_bdt, payment_method, mobile, otp, region_id?, donor_name?, email?}` → OTP verified, chaincode invoke, CSV append, optional ETH anchor, receipt SMS → returns donation row
- `POST /api/fraud/check` — body `{name, score, region_victim_count}` → `{fraudStatus, explanation, ...}`

### Admin-only
- `POST /api/login` (creates token) — **public by nature**
- `POST /api/distribute` — global `FinalizeDistribution`
- `POST /api/update_target` — `UpdateTargetFund`
- `POST /api/region/<id>/initialize` — `InitializeRegion` (body `{region_name, target_fund_bdt}`)
- `POST /api/region/<id>/distribute` — `FinalizeRegionDistribution`
- `GET /api/sms_log` — last 50 SMS log rows
- `GET /api/registration_log` (legacy API also returns last 50)
- `GET /api/proposals`, `GET /api/proposals/<id>`, `POST /api/proposals` (create), `POST /api/proposals/<id>/approve`, `POST /api/proposals/<id>/reject` (body `{reason}`), `POST /api/proposals/<id>/execute` (body `{receipt_hash}`)
- Legacy extra: `GET /api/proposals/all`, `POST /api/proposals/propose`, alias `POST /api/proposals`
- `POST /api/eth/proof` — body `{fabric_tx_hash, amount_bdt, region_id}` → anchors on Sepolia → returns `{eth_tx_hash, etherscan_url}`

---

## 16. Chaincode Function Reference (index)

| # | Function | Type | Auth | Emits |
|---|---|---|---|---|
| 1 | InitializeRegion | invoke | Org1 admin | RegionInitialized |
| 2 | GetRegion | query | any | — |
| 3 | GetAllRegions | query | any | — |
| 4 | RegisterVictim | invoke | Org1 admin | VictimRegistered |
| 5 | RegisterVictimPrivateData | invoke | Org1/Org2 | — |
| 6 | GetVictimPrivateData | query | Org1/Org2 | — |
| 7 | Donate | invoke | any | DonationRecorded |
| 8 | DonateToRegion | invoke | any | DonationRecorded |
| 9 | DonateWithReference | invoke | any | DonationRecorded |
| 10 | GetAllDonations | query | any | — |
| 11 | GetRegionDonations | query | any | — |
| 12 | ProposeVictimPayment | invoke | Org1 admin | PaymentProposed |
| 13 | ApprovePayment | invoke | Org1/2/3 | PaymentApproved |
| 14 | RejectPayment | invoke | Org1/2/3 | PaymentRejected |
| 15 | ExecutePayment | invoke | Org1 admin | PaymentExecuted |
| 16 | GetPaymentProposal | query | any | — |
| 17 | GetPendingProposals | query | any | — |
| 18 | FinalizeRegionDistribution | invoke | Org1 admin | RegionDistributionFinalized |
| 19 | FinalizeDistribution | invoke | Org1 admin | GlobalDistributionFinalized |
| 20 | GetVictim | query | any | — |
| 21 | GetAllVictims | query | any | — |
| 22 | GetRegionVictims | query | any | — |
| 23 | GetContractStats | query | any | — |
| 24 | GetFundProgress | query | any | — |
| 25 | GetDistributionProgress | query | any | — |
| 26 | RecordVictimPayment | invoke | Org1 admin | VictimPaymentRecorded |
| 27 | WithdrawReserve | invoke | Org1 admin | ReserveWithdrawn |
| 28 | UpdateTargetFund | invoke | Org1 admin | TargetFundUpdated |

---

## 17. Security Design Decisions

1. **2-org endorsement on every write** — deploy-time `-ccep "AND('Org1MSP.peer','Org2MSP.peer')"`.
2. **MVCC-safe accounting** — no shared donation counter; totals via range query (`donation:`..`donation;`). (Documented historical failure: shared counter caused only 111/420 to count.)
3. **Certificate-based admin check** — `Org1MSP` + base64 cert containing `ou=admin` / `cn=admin@org1.example.com`.
4. **Duplicate-victim prevention** — insert-existing-victimID check AND `identity:` key for SHA-256 identity hash reuse protection.
5. **Donation reuse protection** — explicit `donationID` cannot be re-submitted.
6. **Private data collection** — NID hash, phone, bank account, address only readable/writable by Org1/Org2.
7. **Multi-sig payment workflow** — 2-of-3 orgs (Govt/NGO/Bank) must approve; reject requires reason; only admin executes an already-APPROVED proposal.
8. **On-chain-first settlement** — bank credit + SMS happen only after the on-chain payment record succeeds (fabric_distribute.py / withdraw_reserve.py).
9. **OTP hardened** — server-side storage of OTP **hash** only, 5-min TTL, max 3 attempts, consumed after use (no client-side OTP bypass).
10. **Admin API auth** — bearer token (1h) via `/api/login`; admin endpoints return 401 without it (verified in server log: `POST /api/login 401`, `GET /api/sms_log 401` when no token).
11. **Receipt anchoring** — SHA-256 receipt hash + receipt ID stored on-chain; CSV receipts re-hashable for verification (`verify_payment.py`).
12. **Public transparency** — Fabric donation proof anchored to public Ethereum Sepolia (`FabricProofAnchor`); `/api/explorer` intentionally unauthenticated.
13. **Privacy of API responses** — identityHash truncated to 18 chars in victim lists; mobile masked (`017****5678`).

---

## 18. How to Run the Whole System

**Full pipeline (Windows PowerShell, needs Docker + WSL Ubuntu):**
```powershell
cd E:\BlockRelief-Fabric - Copy
powershell -ExecutionPolicy Bypass -File run_all.ps1
```
(down + deploy + 420 register + donate + finalize + off-chain distribute + API on :5001)

**Step by step:**
1. `wsl -d Ubuntu -- bash /mnt/e/'BlockRelief-Fabric - Copy'/deploy_blockrelief.sh` (or `rebuild_deploy.sh` for clean + 2-org policy)
2. `wsl -d Ubuntu -- bash /mnt/e/'BlockRelief-Fabric - Copy'/init_regions.sh`
3. `python backend/register_all.py`
4. `wsl -d Ubuntu -- bash /mnt/e/'BlockRelief-Fabric - Copy'/test_lifecycle.sh`   (donate + finalize)
5. `python backend/fabric_distribute.py --no-multisig`   (or run default multi-sig mode)
6. `python backend/fabric_api_v2.py`   → http://127.0.0.1:5001
7. Open `frontend/index_fabric.html` in browser (or visit `http://127.0.0.1:5001/`).

**Optional advanced:**
- Org3: `wsl -d Ubuntu -- bash /mnt/e/'BlockRelief-Fabric - Copy'/network/org3/setup_org3.sh`
- Multi-channel: `network/channels/create_channels.sh` + `network/channels/deploy_chaincode.sh`
- v2 orchestrator with flags: `deploy_v2.sh [--no-org3] [--no-multichannel] [--no-chaincode]`
- Ethereum: set `INFURA_API_KEY`, `ETH_PRIVATE_KEY`, `PROOF_ANCHOR_CONTRACT` (see `ethereum/README.md`); test `python bridge/fabric_to_eth.py`
- SMS: set `SMS_SENDER_EMAIL`, `SMS_SENDER_PASSWORD` (Gmail App Password) before starting API
- Benchmarks: `caliper launch manager --caliper-workspace . --caliper-benchconfig benchmarks/caliper-benchconfig.yaml --caliper-networkconfig benchmarks/fabric-network.yaml`
- Demo-prep: `powershell -ExecutionPolicy Bypass -File demo_setup.ps1` (leaves distribution open at 80% for a live show)

**Admin credentials (demo):** `admin` / `blockrelief2026` (overridable via env).

---

## 19. Known Quirks, Gotchas & Inconsistencies

1. **Original chaincode file name:** Docs reference `blockrelief.go` (e.g., `SUPERVISOR_DEMO.md`, README folder tree) but **only `blockrelief_v2.go` exists**. Use `blockrelief_v2.go`.
2. **Path header in WSL scripts:** `register_all.py` hardcodes `HELPER = "/mnt/e/BlockRelief-Fabric - Copy/register_one.sh"`, and many `.sh` scripts prefer `/mnt/e/BlockRelief-Fabric - Copy` first, then fall back to `/mnt/e/BlockRelief-Fabric`. If the folder were renamed, these paths must be updated.
3. **`deploy_v2.sh` multi-channel chaincode deploy** appears buggy: after `cd /root/chaincode-blockrelief` it calls `./network.sh deployCC ...` which only exists in `$TEST_NETWORK`; likely a defect to fix if the multi-channel path is exercised.
4. **`WithdrawReserve` signature mismatch:** chaincode = `WithdrawReserve(regionID, amountBDT, reason)`; `backend/withdraw_reserve.py` calls `fabric_stats.invoke("WithdrawReserve", reason)` — only 1 arg. The chaincode would return "wrong number of args" style failure. Needs alignment (e.g., withdraw per-region or pass all three args).
5. **Region targets inconsistency:** `init_regions.sh` uses SYLHET=1,000,000 / KURIGRAM=800,000 / SUNAMGANJ=700,000 / NETROKONA=600,000 / FENI=500,000 (total 3.6M), while README/summaries describe per-region targets summing to 1M (300k/250k/200k/150k/100k) and a global 1M target. The global `SystemConfig.targetFundBDT` (default 1M) is independent of region targets.
6. **Victim ID formats mixed:** input CSV uses `V001..V420`; `register_all.py` registers them as-is; but several test/verify scripts (`verify_payment.py`, `query_test.sh`, `SUPERVISOR_DEMO.md`) query numeric IDs `1`, `99`, etc. Old runs of test scripts registered numeric IDs (`1`,`2`) separately — the current 420-row registration uses `V001…`. Recipient lookup by numeric ID may fail on a fresh 420-only ledger.
7. **Multi-sig from UI is all "Org1":** `multi_sig_admin.html` lets you pick an org, but every API call goes through the same Flask identity (Org1 admin). Approvals map the submitting identity MSP, so all approvals appear from the same MSP unless you invoke via the peer CLI with different identities.
8. **Ethereum bridge is opt-in & not deployed:** `FabricProofAnchor.json` `networks."11155111"` is `{}` — no deployed address committed; bridge stays disabled until env vars + deployed contract set.
9. **sms_log Bengali encoding:** The CSV is UTF-8; it may appear as mojibake in ASCII-only console previews. Open in a UTF-8 aware viewer. API forces `utf-8` + `errors="replace"`.
10. **Python SDK vs CLI:** The actual runtime uses WSL `peer` CLI via `fabric_stats.py`, NOT the `hfc` SDK (`fabric_client.py` is a non-installed reference). Connection profiles (`network/*.json`) are mostly unused at runtime.
11. **Two API servers same port:** `fabric_api.py` and `fabric_api_v2.py` both bind :5001 — run only one.
12. **Off-chain donations mirror:** `data/donations_fabric.csv` is an off-chain append mirror; authoritative totals come from the chaincode range query.
13. **Caliper configs reference paths** like `/tmp/chaincode`, `/tmp/fabric-client-org1` — these must exist/symlinked on the machine running Caliper.
14. **`fabric_distribute.py` depends on the original Ganache project** at `E:\fixed BlockRelief - Copy\fixed BlockRelief - Copy\fixed BlockRelief` (imports `Backend.*`). If that folder is missing/moved, distribution script fails.
15. **SPDX comment in Solidity `^0.8.0`** vs Hardhat config example uses `0.8.19` — compatible.
16. **`.venv` path is machine-specific** in `demo_setup.ps1` (`C:\Users\jhhjh\...DockerDesktop.exe`).

---

## 20. Suggested Next Steps

1. **Resolve the Victim-ID inconsistency** — standardize numeric IDs (or keep V-prefix and update `verify_payment.py`/demo docs).
2. **Fix `WithdrawReserve` caller/chaincode signature mismatch** and region-target/inconsistency in `init_regions.sh` vs docs.
3. **Deploy the Solidity contract to Sepolia** and commit the address to `.env`; then bridge anchors will actually work end-to-end.
4. **Implement true multi-org approvals** (invoke chaincode as Org2/Org3 identities, e.g., a small script or API-side wallet abstraction) so the multi-sig UI reflects real 3-org flows.
5. **Run Caliper benchmarks** and capture TPS/latency numbers for the paper (targets in §11).
6. **Write the 20-page paper** per `PROJECT_STATUS.md` outline (HyperRelief), using the recorded metrics, security analysis, and the multi-region/multi-sig/ML/cross-chain contributions.
7. **Optional research extensions** from `Q1_JOURNAL_ENHANCEMENT_ROADMAP.md`: ZK-proof eligibility (`gnark`), homomorphic donation amounts, Oracle/IoT integration, mobile app.

---

## 21. Ports & Services Reference (quick debug table)

| Port | Service | Notes |
|---|---|---|
| 5001 | Flask API (`fabric_api.py` or `fabric_api_v2.py`) | Backend HTTP API + frontend static hosting; admin dashboard default URL |
| 7050 | Orderer (`orderer.example.com`) | gRPC/TLS; `-o localhost:7050` in all peer commands |
| 7051 | peer0.org1.example.com | Org1 (Govt) gRPC |
| 9051 | peer0.org2.example.com | Org2 (NGO) gRPC |
| 11051 | peer0.org3.example.com | Org3 (Bank) gRPC, optional |
| 7054 | ca.org1.example.com | CA-org1 |
| 8054 | ca.org2.example.com | CA-org2 |
| 13054 | ca.org3.example.com | CA-org3, optional |
| 5984 | CouchDB per-peer | state database (CouchDB turned on for Org3 peer; Org1/Org2 default config) |
| Docker network | `fabric_test` | all peer containers joined to it |
| Chaincode port convention | peer:7051→7052, 9051→9052, 11051→11052 | chaincode listen ports set in env for Org3 |

**Container names to grep in `docker ps`:** `peer0.org1.example.com`, `peer0.org2.example.com`, `peer0.org3.example.com`, `orderer.example.com`, `dev-peer*-blockrelief*` (chaincode runtimes), `ca_org1`, `ca_org2`, `couchdb*`.

---

## 22. Inter-File Dependency / Call Graph (critical for safe edits)

### Chaincode
- `blockrelief_v2.go` ← deployed on `mychannel` (default) or `donation-channel`+`relief-channel`. No internal imports besides `contractapi`.
- `collections_config.json` ← consumed only by `deploy_v2.sh` / `network.sh deployCC --collections-config`. **Note: chaincode does not import this file; it is read by Fabric at deploy time only.**

### Backend call chain (runtime)
```
fabric_api_v2.py ──► fabric_stats.py ──► (WSL) peer CLI ──► chaincode in Fabric docker
      │                 ▲
      ├──► fraud_detector.py (imports sklearn; loads ml/fraud_detector.pkl; auto-retrains)
      ├──► sms_gateway_free.py (Gmail SMTP; needs SMS_SENDER_* env)
      ├──► sms_gateway.py (simulator/fallback; write data/sms_log_fabric.csv)
      └──► bridge/fabric_to_eth.py (OPTIONAL; web3; needs INFURA_API_KEY etc.)
```
- `register_all.py` ──► `register_one.sh` (WSL path `/mnt/e/BlockRelief-Fabric - Copy/register_one.sh`) ──► peer CLI; also imports `fraud_detector`; writes `backend/registration_log_fabric.csv`.
- `fabric_distribute.py` ──► **original project** `from Backend import config, receipt_manager, sms_alert` at `E:\fixed BlockRelief - Copy\fixed BlockRelief - Copy\fixed BlockRelief` (re-directed outputs to `data/*_fabric.csv`); ──► `fabric_stats` for on-chain ops; writes `data/bank_accounts_fabric.csv`, `data/receipts_fabric.*`, `data/sms_log_fabric.csv`, `data/failed_payments_fabric.csv`.
- `withdraw_reserve.py` ──► `fabric_stats`; writes `data/reserve_withdrawals_fabric.csv`. ⚠ signature mismatch with chaincode (see §19.4).
- `_start_server.py` ──► `.venv\Scripts\python.exe backend\fabric_api_v2.py`; writes `backend_server.log`, `backend_server_err.log`, `server_pid.txt`.
- `run_all.ps1` / `demo_setup.ps1` ──► `rebuild_deploy.sh`/`deploy_blockrelief.sh` (WSL) + `init_regions.sh` + `register_all.py` + `test_lifecycle.sh` + `fabric_distribute.py --no-multisig` + start API.
- `START.bat` / `FULL_RESET_AND_START.bat` ──► same as above minus the distribute step.

### Network / deploy chain
```
rebuild_deploy.sh → go build → copy to /root/chaincode-blockrelief → go mod vendor
   → network.sh down/up createChannel -c mychannel → deployCC -ccp /root/chaincode-blockrelief
     -ccep "AND('Org1MSP.peer','Org2MSP.peer')" → querycommitted verify
deploy_v2.sh → network up -ca → org3/setup_org3.sh (crypto-config-org3.yaml) → channels/create_channels.sh → deployCC w/ collections_config.json → channels/deploy_chaincode.sh
```

### Frontend → API calls
- `index_fabric.html` (React): `/api/summary`, `/api/donations`, `/api/severity`, `/api/victims`, `/api/regions`, `/api/region/<id>/stats`, `/api/region/<id>/distribute`, `/api/sms_log`, `/api/login`, `/api/distribute`, `/api/update_target`, `/api/payment_methods`, `/api/send_payment_otp`, `/api/simulated_donation`, `/api/victim`.
- `dashboard_v2.html`: `/api/regions`, `/api/victims`, `/api/region/<id>/victims`, `/api/donations`, `/api/summary`.
- `multi_sig_admin.html`: `/api/login`, `/api/proposals`, `POST /api/proposals`, `/api/proposals/<id>/approve|reject|execute`.
- `explorer.html`: `/api/explorer`, `/api/timeseries`.
- `fabric_dashboard.html`: `/api/summary`, `/api/victims`, `/api/victim`.

---

## 23. Truthful Implementation Status (what actually works vs aspirational)

> The repo's own docs (`COMPLETE_SUMMARY.md`, `PROJECT_STATUS.md`, `BANGLA_SUMMARY.md`)
> claim "100% / 75% complete" and mark many items ✅. The table below reflects what the
> **code actually contains** as read, not the marketing claims.

| Feature | Actual status | Evidence |
|---|---|---|
| Chaincode v2 (multi-region + multi-sig + private data) | ✅ Fully written (28 fns) | `blockrelief_v2.go` complete; historical test logs show lifecycle works |
| 420-victim registration pipeline | ✅ Works (ML gate + 2-org invoke) | `registration_log_fabric.csv` = 420 REGISTERED |
| Donation + finalize + reserve lifecycle | ✅ Works | `test_lifecycle.sh` + receipts/bank CSVs show 900k dist / 100k reserve |
| Off-chain bank / receipt / SMS distribution | ✅ Works (was run) | bank_accounts 420 credited, receipts 840 rows, sms_log 15k rows |
| Flask API v1 & v2 | ✅ Both written; v2 is the entry point | server logs show endpoints served |
| Frontends | ✅ All 5 written; served statically / file:// | — |
| ML fraud detector | ✅ Model trained & loadable | `ml/fraud_detector.pkl` + `__main__` self-test |
| Multi-sig chaincode flow | ✅ Logic present, 2/3 majority | BUT end-to-end "real 3-org" approvals never exercised via UI (all one identity, §19.7) |
| Ethereum bridge | ⚠️ Code complete, **not deployed** | `FabricProofAnchor.json` networks.11155111 = `{}`; no contract address in repo |
| Org3 setup | ⚠️ Scripts present, not part of default pipeline | `deploy_v2.sh` default enables it, but `run_all.ps1`/`START.bat` never call it |
| Multi-channel | ⚠️ Scripts present; **not the default**; runtime falls back to `mychannel` | `fabric_stats._resolve_channel()` probe+fallback |
| WithdrawReserve off-chain companion | ❌ Broken (arg mismatch, §19.4) | `withdraw_reserve.py` vs chaincode signature |
| Caliper benchmarks | ⚠️ Configs only; never run in repo | no results files |
| Paper | ❌ Not started | only outlines in docs |
| `deploy_v2.sh` multi-channel chaincode step | ❌ Likely broken (`./network.sh` in wrong dir, §19.3) | — |

---

## 24. Development History Timeline (why the code looks the way it does)

1. **Phase 0 (Ganache/Ethereum):** Original BlockRelief built on Ganache with Solidity (admin-controlled victim registration, donations, distributions). Lives at `E:\fixed BlockRelief - Copy\fixed BlockRelief - Copy\fixed BlockRelief`. Its `Backend/` modules (`config`, `receipt_manager`, `sms_alert`) were reused by the Fabric distribution script.
2. **Phase 1 (Fabric migration):** Ported Solidity → Go chaincode (`blockrelief_v2.go`), switched identity model to X.509/MSP, added SHA-256 identity hashing, receipt anchoring, OTP flow, admin JWT-style tokens. Learned Fabric concepts documented in README (endorsement policy, MVCC, no native crypto).
3. **Phase 2 (v2 Q1-journal enhancements):** Added (a) 5-region multi-region system, (b) 3-org multi-sig payment workflow, (c) private data collections (`collections_config.json`), (d) ML fraud detection (Isolation Forest), (e) Fabric→Ethereum proof-anchor bridge, (f) free email-to-SMS gateway, (g) multi-channel scripts, (h) Org3 (Bank) scripts, (i) Caliper benchmark configs.
4. **Phase 3 (integration polish):** `fabric_api.py` → `fabric_api_v2.py`; `index_fabric.html` React dashboard; region dashboards; multi-sig admin UI; public explorer; offline-safe dashboard; `run_all.ps1` one-command pipeline; `demo_setup.ps1` for supervisor demos; `PROJECT_BUNDLE.md` self-snapshot tooling.
5. **Historical bugs already found & fixed (documented):** MVCC shared-counter count bug (111/420 → range-query fix); registration early-stop only checked every 10th index (now every iteration); on-chain-before-bank ordering in distribution (was bank+SMS first); Go syntax lint fixes (`fix_go.py`, `fix_go2.py`).
6. **Current pending issues** (see §19): `WithdrawReserve` arg mismatch, V-prefix vs numeric victim IDs, `deploy_v2.sh` path bug, region-target doc inconsistency, non-deployed Ethereum contract, single-identity multi-sig demo limitation.