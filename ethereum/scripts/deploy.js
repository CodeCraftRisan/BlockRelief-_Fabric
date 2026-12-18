const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();

  console.log("Deploying FabricProofAnchor with account:", deployer.address);

  const ProofAnchor = await hre.ethers.getContractFactory("FabricProofAnchor");
  const contract = await ProofAnchor.deploy();
  await contract.waitForDeployment();

  const address = await contract.getAddress();
  console.log("FabricProofAnchor deployed to:", address);

  // Verify (optional, requires ETHERSCAN_API_KEY)
  if (hre.network.name !== "hardhat" && process.env.ETHERSCAN_API_KEY) {
    await hre.run("verify:verify", { address, contract: "FabricProofAnchor" });
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});