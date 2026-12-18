# BlockRelief Multi-Channel Architecture

## Overview

BlockRelief uses **2 specialized Fabric channels** for workload segregation and parallel transaction processing:

| Channel | Purpose | Key Transactions |
|---------|---------|------------------|
| `donation-channel` | Fundraising & donations | `Donate`, `DonateToRegion`, `GetAllDonations`, `GetRegionDonations` |
| `relief-channel` | Victim management & distribution | `RegisterVictim`, `FinalizeRegionDistribution`, `ProposeVictimPayment`, `ApprovePayment`, `ExecutePayment` |

## Benefits

1. **Parallel Processing** — Donation and relief transactions don't compete for the same channel resources
2. **Privacy Segregation** — Sensitive victim data stays on `relief-channel`; donation data on `donation-channel`
3. **Scalability** — Each channel can be scaled independently (more peers, different endorsement policies)
4. **Throughput Improvement** — Load-balanced across channels, reducing bottlenecks

## Setup

### Prerequisites
- Fabric test-network running (`network.sh up createChannel -c mychannel`)
- Chaincode built and packaged

### Step 1: Create Channels

```bash
wsl -d Ubuntu
cd /root/fabric-samples/test-network
bash /mnt/e/BlockRelief-Fabric/network/channels/create_channels.sh
```

### Step 2: Deploy Chaincode to Each Channel

```bash
bash /mnt/e/BlockRelief-Fabric/network/channels/deploy_chaincode.sh
```

### Step 3: Update Backend Configuration

Update `backend/fabric_stats.py` to target the appropriate channel:

```python
# For donation queries
query("GetAllDonations", channel="donation-channel")

# For relief queries  
query("GetAllVictims", channel="relief-channel")
```

## Channel-Specific Queries

### donation-channel
```bash
peer chaincode query -C donation-channel -n blockrelief -c '{"Args":["GetAllDonations"]}'
peer chaincode query -C donation-channel -n blockrelief -c '{"Args":["GetFundProgress"]}'
```

### relief-channel
```bash
peer chaincode query -C relief-channel -n blockrelief -c '{"Args":["GetAllVictims"]}'
peer chaincode query -C relief-channel -n blockrelief -c '{"Args":["GetContractStats"]}'
peer chaincode query -C relief-channel -n blockrelief -c '{"Args":["GetPendingProposals"]}'
```

## Paper Section

> "Multi-Channel Architecture for High-Throughput Disaster Relief Blockchain"
> 
> We deploy the BlockRelief system across two dedicated Hyperledger Fabric channels. The `donation-channel` handles all fundraising transactions (donation recording, fund progress queries), while the `relief-channel` manages beneficiary registration, distribution finalization, and multi-signature payment approvals. This channel-based workload segregation enables parallel transaction processing, reducing endorsement bottlenecks and improving overall system throughput.
> 
> ⚠️ **Honesty note (Phase 0 integrity sweep):** puro logic multi-channel-এ measured result **na**. "35% latency improvement" claim-টা **remove kora holo** (koi nohoy experiment chole nai — see `IMPLEMENTATION_PLAN_COMBINED.md` §0 and `SCOPE.md` §6). Single- vs two-channel comparison measured korte gele Phase 3 benchmark-er part hisebe hobe; er age ei claim paper-এ rakhbe NOY.
