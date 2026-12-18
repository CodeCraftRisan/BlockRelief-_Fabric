"""
============================================================
  Block-Relief : Fabric Chaincode Client (Python)
============================================================
  Fabric test network-এ chaincode call করার জন্য।

  NOTE: Hyperledger Fabric-এর Python SDK (`hfc`) পুরানো।
  ভালো উপায়: Node.js SDK ব্যবহার করা।
  এই ফাইলটা একটি reference — কাজ চালানোর সময় তুমি হয়
  hfc বা Node.js SDK ব্যবহার করবে।

  Requirement:
    pip install hfc
============================================================
"""

import asyncio
import json
from pathlib import Path

try:
    from hfc.fabric import Client
except ImportError:
    Client = None


CHANNEL_NAME = "mychannel"
CHAINCODE_NAME = "blockrelief"
CONNECTION_PROFILE = Path(__file__).resolve().parent.parent / "network" / "connection-profile.json"


class FabricClient:
    """Thin wrapper around the Fabric Python SDK."""

    def __init__(self, channel_name: str = CHANNEL_NAME, cc_name: str = CHAINCODE_NAME):
        if Client is None:
            raise RuntimeError(
                "hfc is not installed. Run: pip install hfc\n"
                "Or use the Node.js SDK instead."
            )
        self.channel_name = channel_name
        self.cc_name = cc_name
        self.client = Client(net_profile=str(CONNECTION_PROFILE))
        self._loop = asyncio.new_event_loop()

    # ---- Query ----
    def query(self, fcn: str, *args) -> dict:
        async def _q():
            return await self.client.chaincode_query(
                requestor="admin-org1",
                channel_name=self.channel_name,
                peer_names=["peer0.org1.example.com"],
                fcn=fcn,
                args=list(args),
            )
        return self._loop.run_until_complete(_q())

    # ---- Invoke ----
    def invoke(self, fcn: str, *args) -> dict:
        async def _i():
            return await self.client.chaincode_invoke(
                requestor="admin-org1",
                channel_name=self.channel_name,
                peer_names=["peer0.org1.example.com"],
                fcn=fcn,
                args=list(args),
            )
        return self._loop.run_until_complete(_i())


# ============================================================
#  EXAMPLE: register victims from the new dataset
# ============================================================
def register_victims_from_csv(csv_path: str, client: FabricClient):
    """Read data/processed/blockchain_registration_input.csv and register on-chain.

    IMPORTANT: The NID column already contains a privacy-safe hash. We pass it
    straight through as identityHash — same as the old web3.py flow.
    """
    import pandas as pd

    df = pd.read_csv(csv_path)
    for _, row in df.iterrows():
        victim_id = str(int(row["Victim_ID"]))
        identity_hash = str(row["NID"])
        name = str(row["Name"])
        score = float(row["Vulnerability_Score"])
        amount_bdt = float(row["Allocated_Fund_BDT"])
        region_id = str(row.get("RegionID", "SYLHET")).strip()
        fraud_status = str(row.get("Fraud_Status", "VALID")).strip()

        result = client.invoke(
            "RegisterVictim",
            victim_id,
            region_id,
            identity_hash,
            name,
            f"{score:.2f}",
            f"{amount_bdt:.2f}",
            fraud_status,
        )
        print(f"[{victim_id}] {name} -> {result}")


if __name__ == "__main__":
    fc = FabricClient()
    register_victims_from_csv("../data/blockchain_registration_input.csv", fc)
