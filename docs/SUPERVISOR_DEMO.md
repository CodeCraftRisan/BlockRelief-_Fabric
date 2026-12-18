# BlockRelief — Hyperledger Fabric Supervisor Demo Guide

> **এই গাইড ধাপে ধাপে বলে দেবে কীভাবে supervisor-এর সামনে বসে
> সম্পূর্ণ project দেখাতে হবে।** প্রথমে `demo_setup.ps1` চালিয়ে
> demo-ready state বানাও, তারপর নিচের ধাপগুলো follow করো。

---

## 🎯 প্রথমে Ganache vs Fabric (একদম সহজ ভাবে) — Supervisor-কে এভাবে বলো

> "স্যার, প্রথমে একটা জিনিস স্পষ্ট করি — Ganache আর Hyperledger Fabric-এর পার্থক্য।
> সহজ একটা উদাহরণ দিয়ে বলি:

| | **Ganache (Ethereum)** | **Hyperledger Fabric** |
|---|---|---|
| **উদাহরণ** | **উন্মুক্ত বাজার** 🏪 | **সরকারি ভবন / সদস্য ক্লাব** 🏛️ |
| **কে join করতে পারে?** | **যে কেউ** — শুধু একটা wallet address লাগে | **শুধু invited সংস্থা** — Government, NGO, Bank |
| **লেনদেনের অনুমতি** | একজনই approve করতে পারে | **সব সংস্থা মিলে endorse** করতে হয় |
| **আমার contract-এ** | একটা `admin address` | **Org1 (Govt) + Org2 (NGO)** — ২টা-ই লাগে |
| **নিরাপত্তা** | "একজন বললো তাই হলো" | "সবাই মিলে সম্মত হলে তবেই হলো" |

> **এক লাইনে:** আমার আগের Ganache version-এ একজন admin-ই ভিকটিম register করতে পারত।
> Fabric-এ **Government আর NGO দুইটা সংস্থা মিলে approve** না করলে কোনো transaction
> commit-ই হয় না। তাই একজনও একা করে জাল ভিকটিম ঢোকাতে পারবে না। **এটাই thesis-এর মূল
> পার্থক্য — permissioned blockchain নিরাপত্তা।**"

---

## 📋 আগে ৩০ মিনিট setup (Supervisor আসার আগে)

```powershell
# ১. Docker Desktop চালু করো (বাটনে ক্লিক, ১ মিনিট অপেক্ষা)
# ২. তারপর:
cd E:\BlockRelief-Fabric
powershell -ExecutionPolicy Bypass -File demo_setup.ps1
```

**এই script যা করবে:**
- Fabric network চালু করবে (Org1 + Org2 + Orderer)
- BlockRelief chaincode deploy করবে
- ৪২০ জন beneficiary register করবে
- ৮,০০,০০০ BDT দান করবে (target-এর ৮০%)
- API server চালু করবে

**Setup শেষে এই screen দেখবে:**
```
DEMO READY!
  - 420 victims registered
  - 800,000 / 1,000,000 BDT donated (80%)
  - NOT distributed
  - API: http://127.0.0.1:5001
```

> ⚠️ **গুরুত্বপূর্ণ:** distribute করবে না! যাতে live demo-তে দেখাতে পারো।

---

## 🎤 Part 1: ভূমিকা (কী বলবে)

Supervisor-এর সামনে বসার পর, laptop-এ project খুলে বলো:

> "স্যার, আমার thesis-এর বিষয় হলো **ব্লকচেইন-ভিত্তিক বন্যা ত্রাণ ব্যবস্থাপনা
> সিস্টেম (BlockRelief)**। আগে আমি Ethereum (Ganache) দিয়ে বানিয়েছিলাম,
> কিন্তু আপনার নির্দেশনা অনুযায়ী আমি পুরোটা **Hyperledger Fabric**-এ migrate করেছি।
> এখন আপনাকে দেখাবো কীভাবে Fabric-এ পুরো সিস্টেম কাজ করে।"

---

## 🔍 Part 2: এটা যে Hyperledger Fabric (প্রমাণ) — সবচেয়ে গুরুত্বপূর্ণ!

**Supervisor-কে ৩টা জিনিস দেখাও যা ১০০% প্রমাণ করবে এটা Fabric, Ganache না:**

### প্রমাণ ১: Smart Contract = Go (Solidity না)

Terminal-এ খুলো:
```powershell
notepad "E:\BlockRelief-Fabric\chaincode\blockrelief\blockrelief.go"
```

**বলো:**
> "এই project-এ smart contract-টা Solidity-তে নয়, **Go ভাষায়** লেখা।
> এটাকে Hyperledger Fabric-এ **chaincode** বলে। এখানে `RegisterVictim`,
> `Donate`, `FinalizeDistribution` সব function Go-তে।"

`blockrelief.go`-র মাঝে একটা function দেখাও:
```go
func (s *SmartContract) RegisterVictim(ctx contractapi.TransactionContextInterface,
    victimID string, identityHash string, ...) error {
```

**বলো:** "দেখুন, এটা `contractapi` package import করছে - এটা **Fabric Contract API**,
Ethereum-এর সাথে এর কোনো সম্পর্কই নেই।"

---

### প্রমাণ ২: Docker containers = Fabric

PowerShell-এ:
```powershell
docker ps
```

**Output দেখাবে:**
```
peer0.org1.example.com   hyperledger/fabric-peer:2.5.16
peer0.org2.example.com   hyperledger/fabric-peer:2.5.16
orderer.example.com      hyperledger/fabric-orderer:2.5.16
```

**বলো:**
> "এই image গুলো হলো `hyperledger/fabric-peer` আর `hyperledger/fabric-orderer`।
> Ganache-তে একটা মাত্র node থাকে, কিন্তু এখানে **২টা organization-এর peer
> + ১টা orderer** - এটা permissioned blockchain-এর বাস্তব রূপ।"

---

### প্রমাণ ৩: Two-Organization Endorsement

WSL terminal-এ:
```bash
wsl -d Ubuntu
cd /root/fabric-samples/test-network
./network.sh up 2>&1 | head -20
```

**অথবা** সহজ উপায় - terminal-এ chaincode invoke command দেখাও:
```bash
wsl -d Ubuntu -- bash /mnt/e/BlockRelief-Fabric/register_one.sh "1" "test" "Demo" "50" "1000"
```

**বলো:**
> "প্রতিটা transaction-এ **দুইটা organization (Org1 + Org2) endorse** করতে হয়।
> এটা Fabric-এর সবচেয়ে বড় ফিচার - একটা transaction তখনই valid হয় যখন
> নির্ধারিত সব সংস্থা approve করে। এটাই permissioned blockchain-এর নিরাপত্তা।"

---

## 🖥️ Part 3: Live Demo (একদম শুরু থেকে)

### ধাপ ১: Landing Page দেখাও (প্রথম impression)

```powershell
explorer "E:\BlockRelief-Fabric\frontend\index_fabric.html"
```

Browser-এ **Landing page** খুলবে। **বলো:**
> "এটা আমাদের সম্পূর্ণ web platform। দেখুন —
> - উপরে **live stats**: ৪২০ জন registered beneficiary, ৮,০০,০০০ BDT donated
> - **মিশন** ও **কীভাবে কাজ করে** সেকশন
> - **ক্ষতিগ্রস্ত এলাকা**: সিলেট, কুড়িগ্রাম, সুনামগঞ্জ, ফেনী
> - **motivational quote**
> - নিচে ৩টা portal: Admin, Donor, Recipient"

**Bangla/English toggle** দেখাও (উপরের ডান কোণে) — বলো:
> "পুরো সাইট bilingual — Bangla আর English দুই ভাষাতেই।"

### ধাপ ২: Admin Dashboard দেখাও

উপরে **Admin** tab-এ ক্লিক করো। **বলো:**

> "এখানে Fabric blockchain-এর live state দেখা যাচ্ছে:
> - **৪২০ জন** affected beneficiary on-chain registered
> - **৮,০০,০০০ BDT** donated (80% progress)
> - নিচে সব victim-এর list - নাম, vulnerability score, allocated fund
> - SMS notification log"

**স্ক্রল করে victim list দেখাও** - প্রথম কয়েকজন:
```
1  Hasan Begum   82.32  3,756 BDT
2  Hasan Begum   77.06  3,519 BDT
3  Babul Hossain 76.17  3,478 BDT
```

**বলো:** "প্রত্যেকজন Fabric blockchain-এ registered - শুধু CSV-তে নয়,
আসল on-chain record। আর প্রত্যেকটা record SHA-256 identity hash দিয়ে
privacy-safe।"

### ধাপ ৩: Recipient Portal দেখাও

Recipient tab-এ ক্লিক করো, `1` লিখে Search চাপো।

**বলো:**
> "যেকোনো beneficiary-র status chaincode থেকে query করা যায়।
> এখানে Victim 1-এর score 82.32, allocated 3,756 BDT - সব on-chain থেকে আসছে।"

### ধাপ ৪: Donor Portal দেখাও (LIVE!)

Donor tab-এ ক্লিক করো। **বলো:**
> "এখন দেখাই কীভাবে Fabric-এ দান কাজ করে - এটা পুরোপুরি live।"

1. Amount: `50,000` লিখো
2. Payment Method: `bKash Simulation` 
3. Mobile: `01712345678`
4. **"Send OTP"** চাপো → OTP দেখাবে (যেমন 420890)
5. OTP-টা লিখো
6. **"Confirm Donation"** চাপো

**পরে বলো:**
> "এই দানটা আসলেই **Fabric chaincode-এর Donate function-এ গেছে** - শুধু record না,
> blockchain transaction।"

### ধাপ ৫: Admin-এ গিয়ে দেখাও দান বেড়েছে

Admin tab-এ ফিরে যাও (8 সেকেন্ড পরে auto-refresh হয়)।

**বলো:** "দেখুন, donated এখন 850,000 - এইমাত্র যে দানটা করলেন, এটা chaincode-এ commit হয়েছে।"

> 💡 **টিপ:** এখানে fund progress এখন ৮৫%। target (১০ লক্ষ) পূরণ করতে আরো দান দরকার।

### ধাপ ৬: Target পূরণ করো

**কোথা থেকে:** একটা Terminal খোলো:

```powershell
cd E:\BlockRelief-Fabric
python -c "import sys; sys.path.insert(0, r'backend'); import fabric_stats; print(fabric_stats.invoke('Donate','150000.00'))"
```

**বলো:**
> "আরও 150,000 BDT দান হলো - এখন total 1,000,000, অর্থাৎ 100% target পূরণ হয়েছে।"

Admin tab-এ দেখাও: **Fund Progress: 100%**

### ধাপ ৭: Distribute (LIVE! — এখন admin login লাগে)

Admin tab-এ **"⚡ Finalize Distribution"** বাটনে ক্লিক করো।

**বলো:**
> "এখন distribute করতে **admin login** লাগে - API-তে authentication যোগ করেছি।
> `admin` / `blockrelief2026` দিয়ে login করি।"

Login form-এ `admin` username + `blockrelief2026` password দাও → Login চাপো।
তারপর আবার **"⚡ Finalize Distribution"** চাপো।

**বলো:**
> "এখন target পূরণ হয়েছে, তাই admin distribution finalize করতে পারবে।
> এটা chaincode-এর `FinalizeDistribution` function কল করে:
> - **৯,০০,০০০ BDT** ৪২০ জন beneficiary-এর মধ্যে distribute
> - **১,০০,০০০ BDT** reserve-এ (10%)
>
> আর গুরুত্বপূর্ণ কথা — এই transaction-টাও **Org1 + Org2 দুইটা-ই endorse করে**।"

কয়েক সেকেন্ড পর দেখাবে:
```
Distributed: FINALIZED
Reserve Pool: 100,000
```

### ধাপ ৮: Individual Payment Proof (নতুন! সবচেয়ে বড় improvement)

Terminal-এ চালাও:
```powershell
cd E:\BlockRelief-Fabric
python backend/fabric_distribute.py
```

**বলো:**
> "এখন প্রতিটা victim-এর payment **on-chain record** হচ্ছে — `RecordVictimPayment`
> function দিয়ে। প্রতিটা victim-এর জন্য: paid=true, relief amount, payment reference
> (receipt ID), আর **SHA-256 receipt hash** সব chaincode-এ store হয়।"

তারপর Recipient portal-এ আবার `1` খোঁজো:

**দেখাবে এখন:**
```
Paid: YES
Payment Ref: FRD-2026-1261
ReceiptHash: 0xf3ba9f24c22839ec73...
```

**বলো:**
> "দেখুন — এই victim এখন **on-chain paid = true**। আর এই receipt hash-টা আসল
> receipt-এর SHA-256-এর সাথে হুবহু মিলে। মানে কেউ receipt-টা verify করতে চাইলে
> hash করে on-chain record-এর সাথে match দেখতে পারবে — এটা tamper-proof।"

### ধাপ ৯: Endorsement Policy প্রমাণ

**বলো:**
> "Chaincode deploy-এর সময় আমি **explicit endorsement policy** set করেছি:
> `AND('Org1MSP.peer','Org2MSP.peer')` — মানে দুইটা organization-ই endorse
> না করলে কোনো transaction commit-ই হবে না।"

Terminal-এ দেখাতে পারো:
```powershell
wsl -d Ubuntu -- bash -c "cd /root/fabric-samples/test-network && export PATH=/root/fabric-samples/bin:/usr/bin:/bin && export FABRIC_CFG_PATH=/root/fabric-samples/config && export CORE_PEER_LOCALMSPID=Org1MSP && export CORE_PEER_TLS_ENABLED=true && export CORE_PEER_ADDRESS=localhost:7051 && export CORE_PEER_MSPCONFIGPATH=/root/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp && export CORE_PEER_TLS_ROOTCERT_FILE=/root/fabric-samples/test-network/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt && peer lifecycle chaincode querycommitted --channelID mychannel --name blockrelief --cafile /root/fabric-samples/test-network/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem"
```

**Output-এ Approvals: [Org1MSP: true, Org2MSP: true] দেখাবে**

---

## 📄 Part 4: Off-chain আর্টিফ্যাক্ট দেখাও

**বলো:**
> "Blockchain transaction হওয়ার পর, off-chain সিস্টেম প্রাপকদের bank account-এ
> টাকা credit করে, tamper-proof receipt বানায় আর Bengali SMS পাঠায়।"

Terminal-এ চালাও:

```powershell
cd E:\BlockRelief-Fabric
python backend/fabric_distribute.py
```

**Output দেখাবে:**
```
On-chain: distributed=True, victims=420, totalDistributed=900000
Credited : 420
Total credited : 900,000 BDT
```

তারপর ফাইলগুলো খুলে দেখাও:

```powershell
explorer "E:\BlockRelief-Fabric\data\bank_accounts_fabric.csv"     # bank accounts + balance
explorer "E:\BlockRelief-Fabric\data\receipts_fabric.csv"           # 420 receipts
explorer "E:\BlockRelief-Fabric\data\receipts_fabric\FRD-2026-0001.txt"  # sample receipt
explorer "E:\BlockRelief-Fabric\data\sms_log_fabric.csv"            # Bengali SMS log
```

**bank_accounts দেখিয়ে বলো:**
> "প্রত্যেক beneficiary-র account-এ তাদের allocated fund credit হয়েছে।
> মোট ৯,০০,০০০ BDT - blockchain-এর সাথে মিলে যায়।"

**receipt দেখিয়ে বলো:**
> "প্রতিটা payment-এর জন্য SHA-256 hash সহ receipt - এটা tamper-proof।
> কেউ পরিবর্তন করলে hash মিলবে না।"

**SMS log দেখিয়ে বলো:**
> "প্রত্যেক beneficiary-কে Bengali SMS গেছে - ত্রাণ নিশ্চিত হওয়ার জানানো।"

---

## 🎓 Part 5: Thesis-এ কী লিখবে (Fabric অংশ)

Supervisor-কে বলো thesis-এ এই ৩টা Fabric concept highlight করবে:

### ১. Permissioned Blockchain (vs Ethereum)
> "Ethereum public blockchain - যে কেউ join করতে পারে, শুধু wallet address লাগে।
> Hyperledger Fabric **permissioned** - নির্দিষ্ট organization (যেমন: Government,
> NGO, Bank) participate করে, প্রত্যেক transaction তাদের endorsement চায়।"
>
> **আমার project-এ:** Org1 (Government) + Org2 (Relief Agency) - দুইটা-ই approve
> ছাড়া কোনো transaction commit হয় না।

### ২. Two-Organization Endorsement
> "প্রতিটা `RegisterVictim` / `Donate` transaction-এ **Org1 + Org2 দুইটা-ই
> endorse** করে। একটা endorsement-এ transaction invalid mark হয়।"
>
> **প্রমাণ:** registration-এর সময় ১টা org দিলে "2 of the Endorsement sub-policies
> required" error আসে।

### ৩. MVCC Concurrency Control
> "Fabric-এ একই key-তে parallel transaction পড়লে-লিখলে conflict হয় (MVCC)।
> আমার প্রথম version-এ shared counter-এ read-modify-write করায় ৪২০ জন register-এর
> মাঝে মাত্র ১১১ জন count হচ্ছিল। Fix: **range query দিয়ে count** - প্রতিটা
> transaction নিজের key-তে লিখে, count run-time-এ compute হয়।"
>
> **প্রমাণ:** `victimCount: 420` - সব ৪২০ জন ঠিকঠাক count হচ্ছে।

### ৪. Individual Payment Proof On-Chain (নতুন)
> "প্রতিটা victim-এর payment এখন আলাদা করে on-chain record হয় —
> `RecordVictimPayment` function। paid=true, relief amount, payment reference
> (receipt ID) আর SHA-256 receipt hash — সব chaincode-এ। কেউ receipt hash করে
> on-chain record-এর সাথে match করতে পারে।"

### ৫. Security (নতুন)
> "Admin API-তে authentication যোগ করেছি (login + token), distribute-এর আগে
> token দরকার। OTP এখন server-side verify হয় (hash + expiry + attempt limit)।
> Admin check certificate-এর `OU=admin` দেখে — শুধু organization member নয়।"

---

## ❓ Part 6: সম্ভাব্য প্রশ্ন + উত্তর

### "কেন Ganache-এর বদলে Hyperledger Fabric?"
> "Fabric permissioned blockchain - disaster relief-এ government, NGO, bank-এর
> মতো trusted organization অংশ নেয়। এখানে প্রত্যেক transaction-এ সব সংস্থার
> approval লাগে। Ethereum public - এরকম trusted scenario-র জন্য Fabric বেশি
> realistic।"

### "Ethereum-এর ETH transfer তো আছে, Fabric-এ টাকা যায় কীভাবে?"
> "Fabric-এ native cryptocurrency নেই। smart contract-এ allocation record হয়,
> আর actual disbursement off-chain bank simulator-এর মাধ্যমে হয় - প্রত্যেক
> beneficiary-র bank account-এ credit। এটা বাস্তবেও এমন - relief fund bank-এর
> মাধ্যমে যায়।"

### "আপনার chaincode কী কী করতে পারে?"
> "RegisterVictim, Donate, FinalizeDistribution, WithdrawReserve - ১১টা function,
> সব test করা। duplication protection, target check, reserve logic - সব সলিডিটির মতোই।"

### "৪২০ জন কেন?"
> "আমার dataset-এ ১০০০ জন population registry থেকে বন্যা-ক্ষতিগ্রস্ত এলাকার
> ৪২০ জন selected হয় - Fuzzy AHP দিয়ে scored, তারপর ৯,০০,০০০ BDT allocated।"

### "গোপনীয়তা কীভাবে রাখা হয়?"
> "Chaincode-এ আসল NID রাখা হয় না - **SHA-256 hash** store হয়। `identityHash`
> field-এ শুধু hash - এটা Solidity version-এর মতোই privacy-safe design।"

### "Performance কেমন?"
> "৪২০ জন register-এ ৪ মিনিট লেগেছে (প্রতি transaction ২-org endorsement সহ)।
> Fabric test network-এ এটা স্বাভাবিক। production-এ আরও optimize করা যায়।"

---

## 🎬 Demo-র একটা সুন্দর Summary (শেষে বলবে)

> "সারসংক্ষেপে বললে - আমার BlockRelief project এখন সম্পূর্ণ Hyperledger Fabric-এ:
> - **Chaincode (Go)** - ১১টা function, Solidity থেকে অনুবাদ
> - **৪২০ জন** on-chain registered, 2-org endorsement-এ
> - **Donation → Distribution → Reserve** - সম্পূর্ণ lifecycle
> - **Off-chain** - bank credit, tamper-proof receipt, Bengali SMS
> - **React dashboard** - Fabric chaincode-এর live data
>
> আমি একটা important Fabric challenge (MVCC concurrency) discover করে fix করেছি -
> এটা thesis-এর মূল contribution-এর অংশ।"

---

## ✅ Demo Checklist

- [ ] `demo_setup.ps1` চালানো (৪২০ registered, ৮০% donated, NOT distributed)
- [ ] API server চলছে (`http://127.0.0.1:5001`)
- [ ] Frontend খোলা (`index_fabric.html`)
- [ ] `blockrelief.go` দেখানো (Go = Fabric প্রমাণ)
- [ ] `docker ps` দেখানো (fabric-peer/orderer containers)
- [ ] Admin tab: ৪২০ victim + ৮০% fund
- [ ] Recipient tab: victim lookup
- [ ] Donor tab: live দান (OTP সহ)
- [ ] Admin: 100% fund → Distribute
- [ ] `fabric_distribute.py` → bank + receipt + SMS files দেখানো
- [ ] ৩টা Fabric concept explain করা
