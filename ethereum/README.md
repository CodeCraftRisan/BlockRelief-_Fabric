# Ethereum Bridge Setup Guide

## 1. Prerequisites

```bash
npm install --save-dev hardhat @nomicfoundation/hardhat-toolbox @openzeppelin/contracts
npm install web3 python-dotenv
```

## 2. Get Sepolia Testnet ETH

1. Go to https://sepoliafaucet.com/
2. Enter your Ethereum address
3. Get free Sepolia ETH for testing

## 3. Deploy FabricProofAnchor Contract

### Create hardhat.config.js:

```javascript
require("@nomicfoundation/hardhat-toolbox");
require('dotenv').config();

module.exports = {
  solidity: "0.8.19",
  networks: {
    sepolia: {
      url: `https://sepolia.infura.io/v3/${process.env.INFURA_API_KEY}`,
      accounts: [process.env.ETH_PRIVATE_KEY]
    }
  }
};
```

### Create deploy script (scripts/deploy.js):

```javascript
const hre = require("hardhat");

async function main() {
  console.log("Deploying FabricProofAnchor to Sepolia...");
  
  const FabricProofAnchor = await hre.ethers.getContractFactory("FabricProofAnchor");
  const contract = await FabricProofAnchor.deploy();
  
  await contract.waitForDeployment();
  
  const address = await contract.getAddress();
  console.log(`✅ FabricProofAnchor deployed to: ${address}`);
  console.log(`   View on Etherscan: https://sepolia.etherscan.io/address/${address}`);
  
  // Save address to .env
  console.log(`\nAdd to .env file:`);
  console.log(`PROOF_ANCHOR_CONTRACT=${address}`);
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
```

### Deploy:

```bash
npx hardhat compile
npx hardhat run scripts/deploy.js --network sepolia
```

## 4. Configure Environment Variables

Create `.env` file in project root:

```bash
# Ethereum Sepolia Configuration
INFURA_API_KEY=your_infura_api_key_here
ETH_PRIVATE_KEY=your_ethereum_private_key_here
PROOF_ANCHOR_CONTRACT=deployed_contract_address_here
```

## 5. Test the Bridge

```python
python bridge/fabric_to_eth.py
```

## 6. Integration with Fabric

Update `backend/fabric_api.py` to auto-anchor donations:

```python
from bridge.fabric_to_eth import anchor_donation_to_ethereum

@app.route("/api/simulated_donation", methods=["POST"])
def simulated_donation():
    # ... existing donation logic ...
    
    # After successful Fabric donation:
    fabric_tx_hash = detail  # from fabric_stats.invoke()
    
    # Anchor to Ethereum (async, don't block response)
    try:
        eth_tx = anchor_donation_to_ethereum(
            fabric_tx_hash=fabric_tx_hash,
            amount_bdt=amount_bdt,
            region_id=region_id
        )
        if eth_tx:
            row["EthereumProof"] = eth_tx
    except Exception as e:
        print(f"⚠️  Ethereum anchoring failed: {e}")
    
    return jsonify({"success": True, ...})
```

## 7. Frontend Integration

Add Ethereum proof verification to donation receipt:

```javascript
// In frontend, show Etherscan link
if (donation.EthereumProof) {
    const etherscanUrl = `https://sepolia.etherscan.io/tx/${donation.EthereumProof}`;
    // Display: "✓ Verified on Ethereum" with link
}
```

## Security Notes

⚠️ **NEVER commit .env file to git**
⚠️ **Use separate account for testnet (don't use main wallet)**
⚠️ **Sepolia ETH is free test ETH, has no real value**

## Cost Estimate

- Deployment: ~0.005 ETH (~$10 on mainnet, FREE on Sepolia)
- Each anchor: ~0.0001 ETH (~$0.20 on mainnet, FREE on Sepolia)

For production:
- Use Optimism/Arbitrum (L2) for cheaper gas
- Batch multiple proofs into single transaction
