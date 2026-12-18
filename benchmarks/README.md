# BlockRelief Performance Benchmarking

## Setup

```bash
# Install Caliper CLI
npm install --global @hyperledger/caliper-cli@0.5.0

# Verify installation
caliper --version
```

## Running Benchmarks

```bash
# From project root
caliper launch manager \
  --caliper-workspace . \
  --caliper-benchconfig benchmarks/caliper-benchconfig.yaml \
  --caliper-networkconfig benchmarks/fabric-network.yaml
```

## Benchmark Scenarios

| Scenario | Description | Target TPS (not yet measured) |
|----------|-------------|------------|
| `RegisterVictim` | Register 500 victims | 50 TPS |
| `DonateToRegion` | Region-specific donations | 100 TPS |
| `ProposeVictimPayment` | Create payment proposal | 20 TPS |
| `ApprovePayment` | Multi-sig approval | 30 TPS |
| `ExecutePayment` | Execute approved payment | 25 TPS |

## Expected Metrics — ⚠️ TARGETS, NOT MEASURED

> Phase 0 integrity sweep (`SCOPE.md` §6, `Q1_REVIEW.md` C4): ei numbers **expected/target**,
> kono benchmark run hoy nai ekhono. Caliper config-eta o `Q1_REVIEW` C4 anonh j upor "broken"
> (fake victim ID, wrong proposal-ID format, policy mismatch). Phase 3-e fix + run er por
> **measured** values ei table-e replace hobe.

- **Registration latency:** target ~2s per transaction
- **Donation throughput:** target 80-120 TPS
- **Multi-sig approval time:** target ~3s total (1s per org)
- **End-to-end payment:** target ~6s (propose + 2 approvals + execute)

## Prerequisites

1. Fabric network running (`mychannel` with `blockrelief` chaincode deployed)
2. Caliper connector bindings copied to Fabric test-network
3. TLS certificates accessible at paths specified in `fabric-network.yaml`

## Notes

- Adjust `workers` and `rateControl` based on your machine capacity
- Run `RegisterVictim` first before other scenarios (idempotent keys used)
- `ApprovePayment` and `ExecutePayment` depend on proposals from previous round
