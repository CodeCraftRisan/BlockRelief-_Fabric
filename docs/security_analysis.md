# BlockRelief — Security Analysis Draft (Phase 4)

> Source: `IMPLEMENTATION_PLAN_COMBINED.md` §6, `Q1_REVIEW.md` §M6
> Created: 2026-09-10. Draft format — prose to be refined for paper Section 5.

---

## 1. Threat Model

### Actors (Entities)

| Actor | Type | Description |
|---|---|---|
| **Donor** | Semi-trusted (external) | Submits donation via OTP-gated API; expects receipt + transparency |
| **Victim (beneficiary)** | Trusted party (passive) | Registration data comes from admin/government; victim identity may be impersonated |
| **Org1 Admin (Govt)** | Trusted admin | Proposes victims, distributes funds, executes approved payments |
| **Org2 Admin (NGO)** | Trusted admin | Approves/rejects payment proposals (second signer) |
| **Org3 Admin (Bank)** | Semi-trusted (optional) | Third signature for enhanced 2-of-3 approval on payment proposals |
| **Outsider (non-admin)** | Untrusted | May attempt unauthorized chain writes, data tampering, or impersonation |

### Assets

| Asset | Confidentiality | Integrity | Availability |
|---|---|---|---|
| Victim on-chain data (public) | ✅ public by design | written only by Org1 admin, read by all | on-chain |
| Private victim data (private collection) | Org1+Org2 only (collection policy) | no write outside registration | peer storage |
| Donations ledger | public (range query) | append-only | on-chain |
| Payment proposal + approval state | public (admin-only in API) | immutable once finalized | on-chain |
| Receipt hash binding | used for verification | SHA-256 tamper-evident | off-chain + on-chain |
| Funds (BDT) | N/A (off-chain settlement) | credits gated by on-chain status | bank-level |

### Assumptions
- Fabric peers run inside trusted Docker containers on admin-controlled hosts
- WSL/peer CLI operator is Org1 admin (elevated trust)
- Ethereum Sepolia is untrusted public chain (for proof anchoring, not control)
- ML fraud detection is advisory, not authoritative (admin review overrides)

---

## 2. STRIDE Table (System Components)

| Component | S | T | R | I | D | E | Notes |
|---|---|---|---|---|---|---|---|
| **Chaincode** (on-chain logic) | | T✗ | R✗ | I✗ | D | | 2-org AND endorsement prevents single-org T/R/I; range-query totals I-safe; down-time (D) depends on Fabric network ops |
| **Flask API** (fabric_api_v2.py) | S✗ | | R✗ | | | E✗ | OTP echo ONLY in `BLOCKRELIEF_DEMO_MODE=1` (s10; default off); admin token auth required for write ops (R); login 5/5min per IP + OTP 3/10min per IP rate-limited (s10); public victim endpoints mask names (s10); logs trail |
| **ML fraud detector** | | | | I✗ | | | FLAGGED status stored on-chain (s5) AND enforced at payment time (s10): unreviewed FLAGGED victims are rejected by `ProposeVictimPayment`/`RecordVictimPayment`; release only via admin `ReviewFlaggedVictim` (note mandatory on approve) |
| **Private data collection** | S✓ | T✗ | R✗ | | | | Peer-level S isolation; chaincode access control (only Org1MSP/Org2MSP members read); non-members get `collection access denied` (T/R blocked) |
| **Bridge (fabric_to_eth.py)** | | T✓ | | | | | Ethereum anchoring is additive — no Fabric state modified; external infra trust boundary (Sepolia testnet = public) |
| **SMS gateway** (sms_gateway_free.py) | S✗ | | | | | | Free email-to-SMS: plaintext message content travels via Gmail SMTP to carrier gateway — demo only; acknowledged limitation |

Legend: ✓ = addressed by design, ✗ = known residual risk (see Notes)

---

## 3. Attack Scenarios (Evidence Sources)

### Attack 1 — Single-org fraud payment attempt
**Command sequence (Phase 2 demo script):**
```
run_as 1: ProposeVictimPayment(V001, amount)
run_as 1: ApprovePayment(proposalID)   # only Org1
# → status stays PENDING; ApprovePayment chaincode requires 2 approvals
#   for 2-of-3; 1 approval only → status remains PENDING.
run_as 1: ExecutePayment(proposalID, hash)
# → rejected: "status must be APPROVED" (only PENDING → REJECTED/APPROVED/EXECUTED)
```
**Verification source:** `chaincode/blockrelief/blockrelief_v2.go:1455–1499` (ExecutePayment requires status==APPROVED), `demo_multisig.sh` flow (c)

### Attack 2 — Duplicate victim identity (same NID hash, different ID)
**Command sequence (Phase 1/2):**
```
RegisterVictim("V999", "SYLHET", <same NID hash as V001>, ...)
# → chaincode line 392-398: GetState(identity:<sha256>) returns "1"
#   → returns error "Duplicate victim identity"
```
**Verification:** `test_blockrelief.sh` flow (duplicate identity check), chaincode `keyIdentity` mechanism

### Attack 3 — FLAGGED victim payment attempt → blocked by admin-review gate
**Pipeline step (registration, since s5):**
```
register_all.py → ML gate: check_victim_fraud(name, score, region_count)
  → FLAGGED victims ARE registered on-chain with fraudStatus=FLAGGED
    (so the 90% victim-pool allocation math stays exact)
```
**Payment-time enforcement (s10, live-verified run-04):**
```
ProposeVictimPayment("V200", 2000.00)   # V200 fraudStatus=FLAGGED, reviewed=false
# → chaincode: "Victim V200 is FLAGGED by the ML fraud detector —
#    admin review required before payment" (status:500)
ReviewFlaggedVictim("V200", true, "Manual NID cross-check passed; ...")
ProposeVictimPayment("V200", 2000.00)   # → success (gate released)
```
**Verification:** run-04 live chaincode v2.0 seq2; `backend/fabric_distribute.py` also pre-skips unreviewed FLAGGED victims (`FLAGGED_HOLD`) in both modes.

### Attack 4 — Org3 private data read attempt (collection policy)
**Expected behaviour (on correctly deployed network with private collections):**
```
# Invoke as Org3 (bank) identity:
fabric_stats.invoke_as(3, "GetVictimPrivateData", "V001")
# → chaincode error: "collection access denied" (only Org1MSP + Org2MSP
#   members have memberOnlyRead permission in collections_config.json)
```
**Implementation note:** PDC now deployed by default (s10): `rebuild_deploy.sh` passes `-cccg /root/chaincode-blockrelief/collections.json`; collection `victimPrivateData` policy `OR('Org1MSP.peer','Org2MSP.peer')`, memberOnlyRead/Write. Attack verifiable on any network deployed after run-04.

### Attack 5 — Tampered receipt (hash mismatch detection)
**Command sequence:**
```
# Victim V001 paid on-chain: receiptHash = 0xabc...
# Manipulate local receipt file: change Amount in receipts_fabric.csv

# verify_all.py check 4:
on_chain_hash = fabric_stats.query("GetVictim", "V001")["receiptHash"]
csv_hash = receipts_fabric.csv row for V001["ReceiptHash"]
if on_chain_hash != csv_hash: → FAIL (tamper detected)
```
**Verification:** `backend/verify_all.py` receipt hash match (10 sampled) — 10/10 on run-04; SHA-256 deterministic payload

### Attack 6 — Multi-sig bypass via legacy direct-pay (s10 hardening)
**Before s10:** `RecordVictimPayment` was an unrestricted admin path to mark any victim paid at any amount — a silent bypass of the 2-of-3 workflow.
**After s10 (live-verified run-04):**
```
RecordVictimPayment(V, amount, ref, "")            # → rejected: receipt hash required
RecordVictimPayment(V, 999999.0, ref, hash)        # → rejected: amount != allocation
# (before region finalized)                        # → rejected: distribution not finalized
# (victim already paid, any path)                  # → rejected: already paid
# event: VictimPaymentRecorded {legacy: true}      # auditor-visible as direct pay
```
### Attack 7 — Inflated proposal amount (s10, live-verified run-04)
```
ProposeVictimPayment("V002", "1912.40")   # allocated is 340.60
# → chaincode v2.0: "Proposal amount 1912.40 does not match allocated 340.60 for V002"
```
Even with 2 colliding org approvals, disbursement is bounded by the allocation plan.
### Attack 8 — API brute force (s10, live-verified)
```
for i in 1..6: POST /api/login (wrong creds)
# → attempts 1–5: 401; attempt 6: 429 "Too many login attempts"
# OTP endpoint: 3 requests / 10 min per IP → 429
```
### Attack 9 — PII harvesting from public endpoints (s10, live-verified)
```
GET /api/victims            # → names masked: "Momena Haldar" → "M***** H*****"
                            # → nid/phone/bankAccount fields stripped
GET /api/victims?raw=1      # → 401 without admin token (full data admin-only)
```

---

## 4. Honest Limitations (Discussion Section Material)

1. **No ZK / homomorphic encryption** — private data is plaintext on Org1/Org2 peers; protection is collection-level, not computational.
2. **SMS gateway free but trusted** — free email-to-SMS is best-effort; production requires carrier SMPP/API.
3. **ML fraud detector is synthetic-benchmark** — no real fraud labels; in practice, detector's benefit is deterrence + admin review workflow, not absolute detection.
4. **Ethereum anchoring is proof-of-record** — no Merkle proof from Fabric block included; reviewer may challenge "proof of what?" → honest framing: txid + amount + region commitment as audit trail.
5. **Single-node Fabric** — all benchmarks on test-network; multi-node orderer consensus not evaluated.
6. **Multi-channel not exercised** — documentation removed the "35%" claim; comparison left to future work.
7. **Eth wallet key management** — private key in env var (INFURA_API_KEY + ETH_PRIVATE_KEY) acceptable for demo; production needs HSM/MPC.
8. **OTP demo echo (s10)** — `BLOCKRELIEF_DEMO_MODE=1` returns the OTP in the HTTP response for offline demos; must stay OFF whenever SMS delivery is real.
9. **Default admin password** — `blockrelief2026` fallback when `BLOCKRELIEF_ADMIN_PASSWORD` unset (startup warning printed); production must set the env var.
10. **In-memory rate limiting + tokens** — counters and admin tokens reset on API restart and are per-process; a multi-worker/WAF deployment should move limiting to the gateway.
11. **Legacy direct-pay path retained** — `RecordVictimPayment` (hardened, s10) exists for the documented `--no-multisig` baseline; the multi-sig flow remains the default and recommended path.