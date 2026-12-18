# SCOPE.md — BlockRelief-Fabric Q1 Journal (Locked Scope)

> Phase 0 · Created 2026-09-10 · Source: `IMPLEMENTATION_PLAN_COMBINED.md` §0
> Status: **DRAFT — supervisor sign-off pending** (confirm kore nipor Phase 1 shuru hobe)

---

## 1. Paper contributions (final claim list)

| # | Contribution | Evidence (planned/target) |
|---|---|---|
| 1 | Multi-regional relief architecture (region pools, region-targeted donations, per-region finalize, 90/10 split) | Fixed pipeline + case study run (`runs/run-01`, `run-02`) |
| 2 | **3-org multi-signature payment approval** (2-of-3, application-layer, on top of 2-org endorsement) — real Org1/Org2/Org3 identities | Multi-sig E2E demo + on-chain approval map |
| 3 | **MVCC-safe accounting pattern** — range-query vs shared-counter, with measured write-conflict study under load | Benchmark R6 (conflict rate before/after) |
| 4 | ML-augmented fraud detection with proper evaluation protocol (CV, F1/AUC, baselines) | `ml/evaluation/` artifacts |
| 5 | **Lightweight proof-of-record anchoring** Fabric → Sepolia (real txid, honest positioning) | Deployed contract + Etherscan captures |
| 6 | (Evaluation axis, not headline) Fabric vs EVM (Ganache) comparative study | R7 benchmark |

## 2. Out of scope → Future work

- ZK-proof, homomorphic encryption
- IoT oracle
- Multi-channel (docs-er "35%" claim delete kora hocche)
- Mobile app
- Private data collections: **contribution claim NA** — kintu default deploy-e implement/rakha hobe (deploy + 420 record write + 1 admin read endpoint). Implementation section-e mention, novelty claim noy.

## 3. Two-layer security model (LOCKED)

```
Layer 1 — Endorsement policy (all write txs): AND('Org1MSP.peer','Org2MSP.peer')
         (Org1 government + Org2 NGO — both korte hobe register/donate/finalize)

Layer 2 — Application-layer payment vote (2-of-3):
         Org1 proposes → Org1/Org2/Org3 approve (at least 2) → execute
         (chaincode-level 3-org ccep NA — donation-ke bank endorsement lagbe na)
```

Chaincode function that enforces layer 2: `ProposeVictimPayment` → `ApprovePayment`
(2 of 3 approvals ⇒ APPROVED) → `ExecutePayment` (admin-only, status must be APPROVED).
On-chain `PaymentProposal.approvals` map MSPID→bool keeps the real approval evidence.

## 4. Region target scheme (LOCKED)

| Region | Target (BDT) | Victim pool (90%) | Reserve (10%) |
|---|---|---|---|
| SYLHET | 300,000 | 270,000 | 30,000 |
| KURIGRAM | 250,000 | 225,000 | 25,000 |
| SUNAMGANJ | 200,000 | 180,000 | 20,000 |
| NETROKONA | 150,000 | 135,000 | 15,000 |
| FENI | 100,000 | 90,000 | 10,000 |
| **Total** | **1,000,000** | **900,000** | **100,000** |

**Allocation formula (documented, reproducible):**
`allocation_i = 0.90 × T_region × (score_i / Σ score_in_region)`

**Fuzzy-AHP vulnerability score (documented, reproducible):**
`score_i = Σ (AHP_weight_j × fuzzy_membership_ij)`

| Criterion | AHP weight | Household input |
|---|---:|---|
| Flood exposure | 0.4147 | Water depth (m) |
| House damage | 0.2573 | Structural damage (%) |
| Vulnerable members | 0.1529 | Children/elderly/disabled count |
| Income poverty | 0.0876 | Monthly household income (BDT, inverse membership) |
| Household size | 0.0876 | Household member count |

The expert pairwise matrix has consistency ratio **CR = 0.0081**, below the
accepted 0.10 threshold. Raw criteria, fuzzy memberships, pairwise matrix and
class thresholds are implemented in `backend/fuzzy_vulnerability.py`.

- Per-region allocation sum **exactly** = 90% × region target (±0.01 BDT)
- Score-weighted: higher vulnerability score → higher share (not flat split)
- Generator: `data/generate_dataset.py` (seeded, deterministic) — paper dataset methodology-er source
- README-er 900k/100k story-er sathe consistent

## 5. Victim ID scheme (LOCKED)

`V001 … V420` (V-prefix kept, zero-padded 3 digits). Sob script/docs align:
- `register_all.py`, `fabric_distribute.py`, `verify_payment.py`, demo docs, verify script
- Chaincode `RegisterVictim` duplicate-victimID defense naturally V-prefix-safe
- `data/blockchain_registration_input.csv` regenerate korbe Phase 1-e

## 6. Integrity rules (Phase 0 enumoy)

- "98% fraud accuracy", "35% latency", "50/100 TPS", "2s latency" → **measured na khele paper-e rabe NA**
  (Phase 3-er benchmark er por measured number report hobe; er age "target/expected" hisebe)
- Actual run count report hobe (0 flagged holo 0)
- Docs "100%/75% complete" → status doc `PROJECT_MEMORY.md` e truthful state

## 7. Sign-off

- [ ] Supervisor: scope + 2-layer model + target scheme + V001-V420 confirm
- [ ] `SCOPE.md` locked → amar ata Phase 1 (correctness foundation) shuru hobe
