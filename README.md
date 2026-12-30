# BlockRelief Fabric

[![Fabric contract](https://github.com/CodeCraftRisan/BlockRelief-_Fabric/actions/workflows/contract.yml/badge.svg?branch=main)](https://github.com/CodeCraftRisan/BlockRelief-_Fabric/actions/workflows/contract.yml) · [Run contract tests](#testing) · [Architecture](#architecture) · [Demo workflow](#manual-demo-workflow)

[**Open the interactive demo →**](https://blockrelief-risan.onrender.com) · [![Relief demo](https://github.com/CodeCraftRisan/BlockRelief-_Fabric/actions/workflows/portal.yml/badge.svg?branch=main)](https://github.com/CodeCraftRisan/BlockRelief-_Fabric/actions/workflows/portal.yml)

## Try a relief payment

Choose a demo account without a password. Use **Switch role** in the same tab to follow one payment across organizations. The free host may take a minute to wake up.

1. **NGO** — review the pending Feni proposal and select **Approve**.
2. **Bank** — approve the same proposal to record a second organization’s vote.
3. **Admin** — open **Approvals**, select **Release payment**, then **View receipt**. Download the JSON record or search for `PaymentExecuted` in **Explorer**.

For a new case, submit a **Volunteer** report in Sylhet. As **Admin**, select Sylhet and register the report under **Households**. As **Donor**, simulate the remaining ৳5,000. Switch back to **Admin** to finalize the region and propose a household payment.

### What runs online

The [demo](demo/) calls the [original Go contract](chaincode/blockrelief/blockrelief_v2.go) using Fabric’s in-memory `shimtest.MockStub`. Each session starts with five fictional campaigns and 15 households. The map shows approximate campaign locations. Volunteer reports use sample priority weights. The explorer displays contract events and simulated transaction IDs.

All identities, votes and funds are for demonstration. The public service runs without live Fabric peers, real payment rails, SMS, personal records or the research training data. Sessions expire after one hour or when the service restarts. **End session** clears the current demo immediately.

### Run the public demo locally

```sh
docker build -t blockrelief-demo .
docker run --rm -p 127.0.0.1:10000:10000 blockrelief-demo
```

Open [localhost:10000](http://localhost:10000). The image build runs the demo Go tests. [Portal CI](.github/workflows/portal.yml) exercises the container in Chrome at desktop and mobile widths. The staging script renames the peer entry point only in a temporary build copy.

## Full thesis system

BlockRelief Fabric is a permissioned blockchain application for managing disaster relief operations on Hyperledger Fabric. It combines a Go smart-contract network, a Python/Flask backend, and a browser-based dashboard to demonstrate beneficiary registration, vulnerability-based allocation, donations, multi-signature payments, distribution receipts, SMS notifications, and auditable campaign reporting.

The project is designed as an academic and technical demonstration. It uses Fabric wallet identities and test-network configuration, simulated banking and wallet operations, CSV-based datasets, and public third-party flood and weather APIs.

## Key Features

- **Beneficiary registry**: registers relief recipients on-chain with duplicate-ID protection and optional private data handling.
- **Fuzzy-AHP vulnerability scoring**: calculates beneficiary priority from selected vulnerability criteria and region-level scoring data.
- **Regional relief management**: initializes regions, tracks targets and donations, recalculates allocations, and finalizes distributions.
- **Donation simulation**: supports donor wallet profiles, OTP verification, balance reservation, confirmations, and rollback on transaction failure.
- **Multi-signature payment workflow**: proposes, approves, rejects, and executes victim payments.
- **Cryptographic receipt verification**: anchors receipt hashes on-chain and verifies them against generated CSV receipt records.
- **SMS and email-to-SMS notifications**: supports Gmail SMTP delivery and a CSV simulation fallback.
- **Live relief map**: combines Fabric region data with Bangladesh location metadata and real-time flood/rainfall observations.
- **Volunteer CSV synchronization**: imports beneficiaries from CSV, validates and scores entries, and updates the Fabric ledger and live map.
- **Donation campaign lifecycle**: derives `ACTIVE`, `FUNDED`, and `COMPLETED` campaign states from ledger activity.
- **Performance benchmarking**: includes a Hyperledger Caliper configuration and workload scenarios.

## Architecture

```mermaid
flowchart LR
    Browser[React-style HTML Dashboard] --> API[Flask REST API]
    API --> Fabric[Hyperledger Fabric SDK Calls]
    Fabric --> Chaincode[BlockRelief Go Chaincode]
    Chaincode --> Ledger[(Fabric World State)]
    Chaincode --> PDC[Private Data Collections]

    Volunteer[Volunteer CSV] --> Sync[Volunteer Synchronizer]
    Sync --> API

    API --> Wallet[Simulated Donor Wallets]
    API --> Receipt[Receipt and SMS Services]
    API --> External[Open-Meteo / GloFAS]
```

### Repository Structure

```text
BlockRelief-_Fabric/
├── backend/                 # Flask API, Fabric clients, scoring, receipt, SMS, sync utilities
├── benchmarks/              # Hyperledger Caliper benchmark configuration
├── chaincode/blockrelief/   # Go Fabric smart contracts and private-data configuration
├── data/                    # Runtime datasets, receipts, logs, and wallet records
├── docs/                    # Installation and project documentation
├── frontend/                # HTML/JavaScript dashboard and map interfaces
├── network/                 # Fabric connection profile and channel/Org3 setup scripts
├── ml/                      # Machine-learning-related project assets
├── tests/                   # Python test coverage
├── deploy_blockrelief.sh    # Network and chaincode deployment
├── rebuild_deploy.sh        # Network reset and redeployment
├── run_all.ps1              # Automated Windows pipeline
├── init_regions.sh          # Initial relief-region setup
├── register_all.py          # Beneficiary registration entry point
└── test_lifecycle.sh        # Donation and distribution lifecycle test
```

## Technology Stack

| Area | Technology |
|---|---|
| Blockchain | Hyperledger Fabric 2.x |
| Smart Contracts | Go, Fabric Contract API |
| Backend | Python, Flask, Flask-Cors |
| Data Processing | pandas, NumPy, scikit-learn, joblib |
| Frontend | HTML, CSS, JavaScript, React-style rendering |
| Mapping | Leaflet, Open-Meteo, Copernicus GloFAS |
| Deployment | Docker, Docker Desktop, WSL 2, Bash, PowerShell |
| Benchmarking | Hyperledger Caliper |

## Prerequisites

On Windows, the recommended environment is:

- Windows 10/11 with WSL 2 and Ubuntu
- Docker Desktop with WSL integration enabled
- Hyperledger Fabric samples and binaries
- Go 1.22 or later
- Python 3.10 or later
- PowerShell
- Git
- A Hyperledger Fabric test network using channel `mychannel`

Review `docs/INSTALL.md` for the detailed Fabric installation steps.

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/CodeCraftRisan/BlockRelief-_Fabric.git
cd BlockRelief-_Fabric
```

### 2. Create a Python Environment

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

On Linux or WSL:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 3. Start Hyperledger Fabric

In Ubuntu/WSL, install and configure `fabric-samples`, then deploy the application chaincode:

```bash
cd ~/fabric-samples/test-network
./network.sh down
./network.sh up createChannel -c mychannel -ca

./network.sh deployCC \
  -ccn blockrelief \
  -ccp /path/to/BlockRelief-_Fabric/chaincode/blockrelief \
  -ccl go \
  -ccep "AND('Org1MSP.peer','Org2MSP.peer')"
```

For a repository-managed setup from WSL:

```bash
bash rebuild_deploy.sh
bash init_regions.sh
```

### 4. Run the Full Windows Pipeline

Docker Desktop and WSL must be running before executing:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_all.ps1
```

The script can select a different WSL distribution through an environment variable:

```powershell
$env:BLOCKRELIEF_WSL_DISTRO = "Ubuntu-22.04"
```

The pipeline resets the test network, initializes regions, registers beneficiaries, runs the donation/distribution lifecycle, processes off-chain distribution records, and starts the web API.

### 5. Start the API and Dashboard Manually

```powershell
.\.venv\Scripts\python.exe backend\fabric_api_v2.py
```

Open:

- Dashboard: `http://127.0.0.1:5001/`
- API summary: `http://127.0.0.1:5001/api/summary`
- Simple Fabric dashboard: `http://127.0.0.1:5001/fabric_dashboard.html`

## Manual Demo Workflow

1. Ensure Docker Desktop and the Fabric test network are running.
2. Deploy or redeploy the `blockrelief` chaincode.
3. Initialize relief regions.
4. Register beneficiaries:

   ```powershell
   python backend/register_all.py
   ```

5. Run the lifecycle test in WSL:

   ```bash
   bash test_lifecycle.sh
   ```

6. Generate off-chain payments, receipts, and SMS records:

   ```powershell
   python backend/fabric_distribute.py --no-multisig
   ```

7. Start the Flask API and open the dashboard.

## Smart-Contract Operations

The main chaincode contract is implemented in `chaincode/blockrelief/blockrelief_v2.go`.

### Region and Beneficiary Operations

| Method | Purpose |
|---|---|
| `InitializeRegion` | Creates a relief region and target fund |
| `RegisterVictim` | Registers a beneficiary with allocation and vulnerability data |
| `RegisterVictimPrivateData` | Stores sensitive beneficiary data in a private-data collection |
| `RecalculateRegionAllocations` | Recalculates regional victim-pool allocations |
| `GetVictim` | Retrieves a beneficiary record |
| `GetAllVictims` | Returns all beneficiary records |
| `GetRegionVictims` | Returns beneficiaries for a region |

### Donation Operations

| Method | Purpose |
|---|---|
| `Donate` | Records a donation in the contract |
| `DonateToRegion` | Associates a donation with a relief region |
| `DonateWithReference` | Records a donation with an external reference |
| `GetAllDonations` | Returns the donation ledger |
| `GetRegionDonations` | Returns donations for a region |

### Payment and Distribution Operations

| Method | Purpose |
|---|---|
| `ProposeVictimPayment` | Creates a multi-signature payment proposal |
| `ApprovePayment` | Records an organization approval |
| `RejectPayment` | Rejects a proposal with an audit reason |
| `ExecutePayment` | Executes an approved proposal and anchors a receipt hash |
| `FinalizeRegionDistribution` | Finalizes distribution for one region |
| `FinalizeDistribution` | Finalizes the overall distribution |
| `RecordVictimPayment` | Records direct victim payment information |
| `ReviewFlaggedVictim` | Updates the review status of a flagged beneficiary |
| `WithdrawReserve` | Withdraws from the reserve with an audit event |

### Query Operations

| Method | Purpose |
|---|---|
| `GetContractStats` | Returns overall contract state |
| `GetFundProgress` | Returns donation progress |
| `GetDistributionProgress` | Returns distribution progress |
| `GetAllRegions` | Returns all registered regions |
| `GetAllProposals` | Returns all payment proposals |
| `GetPendingProposals` | Returns pending payment proposals |

## REST API

The Flask service exposes the dashboard and JSON endpoints on port `5001`.

| Endpoint | Purpose |
|---|---|
| `GET /api/summary` | Main dashboard summary |
| `GET /api/fabric_stats` | Contract-level blockchain state |
| `GET /api/victims` | Beneficiary records |
| `GET /api/regions` | Registered regions |
| `GET /api/map/regions` | Regions combined with live environmental observations |
| `GET /api/donations` | Donation records |
| `GET /api/donation_summary` | Aggregate donation information |
| `GET /api/donor-profiles` | Simulated donor profiles and wallet balances |
| `POST /api/simulated_donation` | Simulated wallet debit and Fabric donation |
| `POST /api/send_payment_otp` | OTP generation for payment authorization |
| `GET /api/sms_log` | SMS notification records |
| `GET /api/proposals/all` | All multi-signature payment proposals |
| `POST /api/proposals` | Create a payment proposal |
| `POST /api/distribute` | Trigger distribution processing |
| `GET /api/volunteer-sync/status` | Volunteer CSV synchronization status |
| `POST /api/volunteer-sync` | Run an authenticated synchronization cycle |
| `GET /api/campaigns` | Regional campaign lifecycle and progress |

Protected administrative endpoints require authentication. Password and credential values must be supplied through the application environment and must not be committed to the repository.

## Volunteer CSV Synchronization

The backend watches `data/volunteer_entries.csv` periodically. One row represents one beneficiary. The synchronizer validates the row, computes the Fuzzy-AHP score, creates or uses a Fabric region, registers the beneficiary, recalculates allocations, and updates the live dashboard.

Required fields:

```text
Victim_ID
NID
Name
Water_Depth_M
House_Damage_Pct
Household_Size
Monthly_Income_BDT
Vulnerable_Members
RegionID
```

For a new region, also provide:

```text
RegionName
District
Division
Latitude
Longitude
Target_Fund_BDT
```

Coordinates must be inside Bangladesh and target funds must be positive. Leave synchronization status and calculated fields blank for a normal import; the synchronizer fills them.

A failed record receives `FAILED` status. Correct the record and set `Sync_Status` to `RETRY` to process it again.

## SMS Configuration

Real SMS delivery uses Gmail SMTP with an application password. The fallback mode records simulated messages in `data/sms_log_fabric.csv`.

```powershell
$env:SMS_SENDER_EMAIL = "your_email@gmail.com"
$env:SMS_SENDER_PASSWORD = "your_app_password"
```

Use a dedicated test account and never commit email credentials or application passwords.

## Receipt Verification

Each payment can store an on-chain receipt hash. The hash is generated from the receipt file and compared with the payment record.

```python
import hashlib

receipt_path = "data/receipts_fabric/receipt-001.txt"
with open(receipt_path, "rb") as receipt:
    digest = hashlib.sha256(receipt.read()).hexdigest()

print(digest)
```

The chaincode receipt reference and the generated SHA-256 digest should match for a successful verification.

## Benchmarking

Hyperledger Caliper configuration is available in `benchmarks/`.

```bash
caliper launch manager \
  --caliper-workspace . \
  --caliper-benchconfig benchmarks/caliper-benchconfig.yaml \
  --caliper-networkconfig benchmarks/fabric-network.yaml
```

The available workload scenarios include beneficiary registration, regional donations, payment proposals, approvals, and payment execution.

## Testing

### Go contract tests

From the repository root, use Go 1.25 (the CI version) to run the contract against an in-memory Fabric stub. This requires no Docker, enrolled identities, donor CSVs or running peers. The first run downloads Go modules.

```sh
cd chaincode/blockrelief
go test -mod=readonly -count=1 -v ./...
cd ../..
```

[These tests](chaincode/blockrelief/blockrelief_test.go) compare donation records across two independent stubs, check progress after a duplicate reference, reject malformed timestamps and follow a payout through two organizations. Timestamps come from the transaction proposal in UTC. They do not establish the ledger commit time. The mock tests do not exercise real endorsement or ordering.

### Python wallet tests

From the repository root:

```powershell
python -m pytest tests/test_donor_wallets.py -v
```

For Fabric lifecycle validation:

```bash
bash test_lifecycle.sh
bash verify_final.sh
```

Test state is separate from the Fabric ledger. Reset the network and re-register beneficiaries when regenerating a demonstration dataset.

## Security and Data Notes

- This repository is a demonstration system, not a production banking or identity platform.
- Fabric identities, private keys, wallet credentials, and connection profiles must be kept outside source control in production.
- OTP values, balances, bank transfers, SMS delivery, and donor accounts are simulated where noted.
- Beneficiary NIDs should be replaced with hashes or managed through Fabric private data before real-world use.
- No PII fields should be added to public ledger keys or world-state records.
- The live environment API is an external data source and may require network access or quota availability.
- Use a private dataset and approved governance controls for real beneficiary information.

## Documentation

Additional project-specific documentation is available in:

- `docs/INSTALL.md`
- `docs/MACHINE_SPECIFIC_PATHS.md`
- `docs/SCOPE.md`
- `docs/SUPERVISOR_DEMO.md`
- `docs/security_analysis.md`
- `benchmarks/README.md`

## Contributing

Contributions are welcome. Before submitting a change:

1. Create a focused branch.
2. Add or update relevant tests.
3. Verify the chaincode compiles with Go.
4. Verify the Flask API and dashboard locally.
5. Document configuration or setup changes in the README or `docs/`.

## License

No license file is currently included in this repository. Copyright terms should be clarified before reuse or redistribution.
