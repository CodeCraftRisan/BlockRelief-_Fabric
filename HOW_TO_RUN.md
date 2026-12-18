# BlockRelief-Fabric: Step-by-Step Run Guide

## Prerequisites

- Docker Desktop installed and running
- WSL2 with Ubuntu installed
- Python 3.9+ installed
- Git installed
- Node.js/npm (only for Caliper benchmarks)

---

## Step 1: Start Fabric Network

Open PowerShell and run:

```powershell
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/deploy_blockrelief.sh
```

This will:
- Start Docker containers (peer0.org1, peer0.org2, orderer, CA, CouchDB)
- Create `mychannel`
- Deploy `blockrelief` chaincode v2

**Verify:**
```powershell
docker ps
```
You should see containers like `peer0.org1.example.com`, `peer0.org2.example.com`, `orderer.example.com`.

---

## Step 2: Add Org3 (Bank) — Optional

```powershell
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/network/org3/setup_org3.sh
```

This adds the Bank peer (`peer0.org3.example.com`) to the network so 3-org multi-sig works.

---

## Step 3: Register 420 Beneficiaries

```powershell
python E:\BlockRelief-Fabric\backend\register_all.py
```

This registers all 420 victims on-chain. Takes 2-5 minutes.

---

## Step 4: Start the API Server

Open a NEW PowerShell window:

```powershell
cd E:\BlockRelief-Fabric\backend
python fabric_api_v2.py
```

You should see:
```
============================================================
  BlockRelief-Fabric v2 API (Enhanced)
  http://127.0.0.1:5001
============================================================

✅ FEATURES:
  - Multi-region support
  - Multi-org payment approval
  - ML fraud detection integration
  - Ethereum bridge (if configured)
  - SMS gateway (FREE email-to-SMS)
  - Multi-channel architecture
  - Backward compatible with index_fabric.html
```

### Optional: Enable FREE SMS

If you want actual SMS sent to donor/victim mobiles:

```powershell
$env:SMS_SENDER_EMAIL = "your_email@gmail.com"
$env:SMS_SENDER_PASSWORD = "your_gmail_app_password"
python fabric_api_v2.py
```

**How to get Gmail App Password:**
1. Go to https://myaccount.google.com/apppasswords
2. Generate "App Password" for "Mail"
3. Use that 16-char password here

---

## Step 5: Open Frontend

Open a NEW PowerShell window:

```powershell
explorer "E:\BlockRelief-Fabric\frontend\index_fabric.html"
```

Or for the v2 dashboard:
```powershell
explorer "E:\BlockRelief-Fabric\frontend\dashboard_v2.html"
```

Or for multi-sig admin:
```powershell
explorer "E:\BlockRelief-Fabric\frontend\multi_sig_admin.html"
```

---

## Step 6: Test the System

### Admin Panel
1. Click "Admin" tab in `index_fabric.html`
2. Login with: `admin` / `blockrelief2026`
3. You should see:
   - 420 beneficiaries registered
   - Fund progress gauge
   - Victim list with scores and allocations
   - SMS log

### Donor Portal
1. Click "Donor" tab
2. Enter amount (e.g., 50,000 BDT)
3. Select payment method
4. Enter mobile number
5. Click "Send OTP" — OTP appears on screen (demo mode)
6. Enter OTP and click "Confirm Donation"
7. Donation recorded on Fabric blockchain

### Recipient Portal
1. Click "Recipient" tab
2. Enter Victim ID (e.g., `1`)
3. See on-chain registration and relief status

---

## Step 7: Run Benchmarks (Optional)

```bash
npm install --global @hyperledger/caliper-cli@0.5.0
cd E:\BlockRelief-Fabric
caliper launch manager \
  --caliper-workspace . \
  --caliper-benchconfig benchmarks\caliper-benchconfig.yaml \
  --caliper-networkconfig benchmarks\fabric-network.yaml
```

---

## Step 8: Multi-Channel Setup (Optional)

```powershell
wsl -d Ubuntu
cd /root/fabric-samples/test-network
bash /mnt/e/BlockRelief-Fabric/network/channels/create_channels.sh
bash /mnt/e/BlockRelief-Fabric/network/channels/deploy_chaincode.sh
```

This creates `donation-channel` and `relief-channel` for parallel processing.

---

## Troubleshooting

### "Docker is not running"
- Start Docker Desktop
- Wait 1-2 minutes for it to initialize

### "Cannot connect to Fabric"
- Check Docker containers: `docker ps`
- Check WSL Ubuntu is running: `wsl -d Ubuntu`
- Check API server is running on port 5001

### "OTP not received"
- SMS gateway is in SIMULATION mode by default
- Set `SMS_SENDER_EMAIL` and `SMS_SENDER_PASSWORD` for real SMS
- Or check `data/sms_log_fabric.csv` for simulated logs

### "Multi-sig approval not working"
- Ensure Org3 (Bank) peer is added: `network/org3/setup_org3.sh`
- Or use `multi_sig_admin.html` which simulates org approval

---

## File Structure

```
E:\BlockRelief-Fabric\
├── backend\
│   ├── fabric_api_v2.py      ← START THIS (port 5001)
│   ├── fabric_stats.py        ← Fabric chaincode helper
│   ├── fraud_detector.py      ← ML fraud detection
│   ├── sms_gateway_free.py    ← FREE SMS gateway
│   └── register_all.py        ← Register 420 victims
├── frontend\
│   ├── index_fabric.html      ← Main dashboard
│   ├── dashboard_v2.html      ← v2 multi-region dashboard
│   └── multi_sig_admin.html   ← Multi-sig admin panel
├── chaincode\blockrelief\
│   ├── blockrelief_v2.go      ← Go chaincode
│   └── collections_config.json
├── network\
│   ├── connection-profile.json
│   ├── channels\              ← Multi-channel setup
│   └── org3\                  ← Bank org setup
├── benchmarks\                ← Caliper configs
└── data\                      ← CSV data files
```

---

## Quick Start (One-Liner)

```powershell
# Terminal 1: Start network
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/deploy_blockrelief.sh

# Terminal 2: Register victims
python E:\BlockRelief-Fabric\backend\register_all.py

# Terminal 3: Start API
cd E:\BlockRelief-Fabric\backend; python fabric_api_v2.py

# Terminal 4: Open frontend
explorer "E:\BlockRelief-Fabric\frontend\index_fabric.html"
```
