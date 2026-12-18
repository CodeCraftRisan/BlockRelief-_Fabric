"""
============================================================
  Cross-Chain Bridge: Fabric → Ethereum Sepolia

  Anchors Fabric donation proofs to Ethereum for public
  transparency. Anyone can verify donations on Etherscan.
============================================================
"""

from web3 import Web3
try:
    from web3.middleware import geth_poa_middleware  # web3 < 7
except ImportError:  # web3 >= 7 renamed the middleware
    try:
        from web3.middleware.proof_of_authority import (
            ExtraDataToPOAMiddleware as geth_poa_middleware,
        )
    except ImportError:
        geth_poa_middleware = None
import json
import time
import os
from pathlib import Path


def _to_bytes32(fabric_tx_hash: str) -> bytes | None:
    """Convert a (hex) string to bytes32. Returns None for non-hex input.

    Phase 3 / C5 fix: previously `bytes.fromhex("FABRIC-TX-SUCCESS")` raised
    ValueError and the bridge silently swallowed it — every anchor failed.
    Now we validate and surface a clear error instead.
    """
    if not fabric_tx_hash:
        return None
    s = fabric_tx_hash
    if s.startswith("0x"):
        s = s[2:]
    s = s.strip()
    if len(s) < 2 or not all(c in "0123456789abcdefABCDEF" for c in s):
        return None
    return bytes.fromhex(s.ljust(64, "0"))


class FabricEthereumBridge:
    def __init__(self, infura_key=None, private_key=None, contract_address=None):
        """
        Initialize bridge to Ethereum Sepolia testnet

        Args:
            infura_key: Infura API key for Sepolia
            private_key: Ethereum account private key (with Sepolia ETH)
            contract_address: Deployed FabricProofAnchor contract address
        """
        # Load from environment if not provided
        self.infura_key = infura_key or os.getenv("INFURA_API_KEY")
        self.private_key = private_key or os.getenv("ETH_PRIVATE_KEY")
        self.contract_address = contract_address or os.getenv("PROOF_ANCHOR_CONTRACT")

        if not self.infura_key:
            print("[WARN] INFURA_API_KEY not set - bridge disabled")
            self.w3 = None
            return

        # Connect to Sepolia
        sepolia_url = f"https://sepolia.infura.io/v3/{self.infura_key}"
        self.w3 = Web3(Web3.HTTPProvider(sepolia_url))
        if geth_poa_middleware is not None:
            self.w3.middleware_onion.inject(geth_poa_middleware, layer=0)

        if not self.w3.is_connected():
            print("[ERR] Failed to connect to Ethereum Sepolia")
            self.w3 = None
            return

        print(f"[OK] Connected to Ethereum Sepolia (Chain ID: {self.w3.eth.chain_id})")

        # Load account
        if self.private_key:
            self.account = self.w3.eth.account.from_key(self.private_key)
            balance = self.w3.eth.get_balance(self.account.address)
            try:
                print(f"   Account: {self.account.address}")
                print(f"   Balance: {self.w3.from_wei(balance, 'ether')} ETH")
            except UnicodeEncodeError:
                pass
        else:
            print("[WARN] ETH_PRIVATE_KEY not set - cannot send transactions")
            self.account = None

        # Load contract
        if self.contract_address:
            self.contract = self._load_contract()
        else:
            print("[WARN] PROOF_ANCHOR_CONTRACT not set - bridge inactive")
            self.contract = None

    def _load_contract(self):
        """Load FabricProofAnchor contract"""
        abi_path = Path(__file__).parent.parent / "ethereum" / "FabricProofAnchor.json"

        if not abi_path.exists():
            print(f"[WARN] Contract ABI not found at {abi_path}")
            return None

        with open(abi_path) as f:
            contract_json = json.load(f)

        contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(self.contract_address),
            abi=contract_json['abi']
        )

        print(f"   Contract: {self.contract_address}")
        return contract

    def anchor_donation(self, fabric_tx_hash, amount_bdt, region_id):
        """
        Anchor a Fabric donation to Ethereum

        Args:
            fabric_tx_hash: Fabric transaction hash (hex string)
            amount_bdt: Donation amount in BDT
            region_id: Region ID

        Returns:
            str: Ethereum transaction hash, or None if failed
        """
        if not self.w3 or not self.contract or not self.account:
            print("[ERR] Bridge not configured properly")
            return None

        try:
            fabric_tx_bytes = _to_bytes32(fabric_tx_hash)
            if fabric_tx_bytes is None:
                print(f"[ERR] Invalid (non-hex) Fabric tx hash: {fabric_tx_hash!r}")
                return None

            # Convert amount to integer (multiply by 100 for 2 decimal precision)
            amount_int = int(amount_bdt * 100)

            # Build transaction
            tx = self.contract.functions.anchorFabricTx(
                fabric_tx_bytes,
                amount_int,
                region_id
            ).build_transaction({
                'from': self.account.address,
                'nonce': self.w3.eth.get_transaction_count(self.account.address),
                'gas': 200000,
                'gasPrice': self.w3.eth.gas_price,
                'chainId': 11155111  # Sepolia chain ID
            })

            # Sign transaction
            signed_tx = self.account.sign_transaction(tx)

            # Send transaction
            tx_hash = self.w3.eth.send_raw_transaction(signed_tx.rawTransaction)

            print(f"[OK] Anchored to Ethereum: {tx_hash.hex()}")
            print(f"   View on Etherscan: https://sepolia.etherscan.io/tx/{tx_hash.hex()}")

            # Wait for confirmation (optional)
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)

            if receipt['status'] == 1:
                print(f"   [OK] Confirmed in block {receipt['blockNumber']}")
                return tx_hash.hex()
            else:
                print(f"   [ERR] Transaction failed")
                return None

        except Exception as e:
            print(f"[ERR] Ethereum anchor failed: {e}")
            return None

    def verify_proof(self, fabric_tx_hash):
        """
        Verify if a Fabric tx is anchored on Ethereum

        Args:
            fabric_tx_hash: Fabric transaction hash

        Returns:
            dict: {exists: bool, amount_bdt: float, region_id: str, timestamp: int}
        """
        if not self.w3 or not self.contract:
            return {"exists": False, "error": "Bridge not configured"}

        try:
            fabric_tx_bytes = _to_bytes32(fabric_tx_hash)
            if fabric_tx_bytes is None:
                print(f"[WARN] Invalid (non-hex) Fabric tx hash: {fabric_tx_hash!r}")
                return {"exists": False, "error": "Invalid hex hash"}

            # Query contract
            exists, amount_int, region_id = self.contract.functions.verifyProof(fabric_tx_bytes).call()

            if exists:
                # Get full proof details
                proof = self.contract.functions.proofs(fabric_tx_bytes).call()
                return {
                    "exists": True,
                    "amount_bdt": amount_int / 100.0,
                    "region_id": region_id,
                    "timestamp": proof[2]  # timestamp field
                }
            else:
                return {"exists": False}

        except Exception as e:
            print(f"[WARN] Verification failed: {e}")
            return {"exists": False, "error": str(e)}

    def get_total_proofs(self):
        """Get total number of anchored proofs"""
        if not self.w3 or not self.contract:
            return 0

        try:
            return self.contract.functions.totalProofs().call()
        except Exception as e:
            print(f"[WARN] Could not get total proofs: {e}")
            return 0


# Global bridge instance
_bridge = None

def get_bridge():
    """Get or create bridge singleton"""
    global _bridge
    if _bridge is None:
        _bridge = FabricEthereumBridge()
    return _bridge


def anchor_donation_to_ethereum(fabric_tx_hash, amount_bdt, region_id):
    """
    Main function to anchor a Fabric donation to Ethereum

    Args:
        fabric_tx_hash: Fabric transaction hash
        amount_bdt: Donation amount in BDT
        region_id: Region ID

    Returns:
        str: Ethereum transaction hash or None
    """
    bridge = get_bridge()
    return bridge.anchor_donation(fabric_tx_hash, amount_bdt, region_id)


def verify_fabric_proof(fabric_tx_hash):
    """Verify if a Fabric donation is anchored on Ethereum"""
    bridge = get_bridge()
    return bridge.verify_proof(fabric_tx_hash)


if __name__ == "__main__":
    # Test the bridge
    print("=== Testing Ethereum Bridge ===\n")

    bridge = FabricEthereumBridge()

    if bridge.w3 and bridge.contract:
        # Test verification
        test_tx = "0x1234567890abcdef" * 4  # 32 bytes
        result = bridge.verify_proof(test_tx)
        print(f"Verification test: {result}")

        # Get total proofs
        total = bridge.get_total_proofs()
        print(f"Total proofs anchored: {total}")
    else:
        print("Bridge not configured. Set environment variables:")
        print("  INFURA_API_KEY=your_infura_key")
        print("  ETH_PRIVATE_KEY=your_private_key")
        print("  PROOF_ANCHOR_CONTRACT=deployed_contract_address")
