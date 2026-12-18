require("@nomicfoundation/hardhat-toolbox");

require("dotenv").config();

const INFURA = process.env.INFURA_API_KEY || "";
const PK = process.env.ETH_PRIVATE_KEY || "";

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: "0.8.20",
  networks: {
    hardhat: {
      chainId: 31337,
    },
    sepolia: {
      url: INFURA ? `https://sepolia.infura.io/v3/${INFURA}` : "",
      accounts: PK ? [PK] : [],
      chainId: 11155111,
    },
  },
  etherscan: {
    apiKey: process.env.ETHERSCAN_API_KEY || "",
  },
};