// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/**
 * @title FabricProofAnchor
 * @dev Anchors Hyperledger Fabric transaction proofs to Ethereum
 *      for public transparency and verification
 */
contract FabricProofAnchor {
    struct FabricProof {
        bytes32 fabricTxHash;
        uint256 amountBDT;      // Amount in BDT (multiplied by 100 for precision)
        uint256 timestamp;
        string regionID;
        address anchoredBy;
    }

    mapping(bytes32 => FabricProof) public proofs;
    uint256 public totalProofs;

    event FabricTxAnchored(
        bytes32 indexed fabricTxHash,
        uint256 amountBDT,
        string regionID,
        uint256 timestamp,
        address indexed anchoredBy
    );

    /**
     * @dev Anchor a Fabric donation transaction to Ethereum
     * @param _fabricTxHash Fabric transaction hash (bytes32)
     * @param _amountBDT Donation amount in BDT * 100 (for precision)
     * @param _regionID Region ID (e.g., "SYLHET", "KURIGRAM")
     */
    function anchorFabricTx(
        bytes32 _fabricTxHash,
        uint256 _amountBDT,
        string memory _regionID
    ) external {
        require(proofs[_fabricTxHash].timestamp == 0, "Already anchored");
        require(_amountBDT > 0, "Amount must be > 0");
        require(bytes(_regionID).length > 0, "Region ID required");

        proofs[_fabricTxHash] = FabricProof({
            fabricTxHash: _fabricTxHash,
            amountBDT: _amountBDT,
            timestamp: block.timestamp,
            regionID: _regionID,
            anchoredBy: msg.sender
        });

        totalProofs++;

        emit FabricTxAnchored(_fabricTxHash, _amountBDT, _regionID, block.timestamp, msg.sender);
    }

    /**
     * @dev Verify if a Fabric transaction is anchored
     * @param _fabricTxHash Fabric transaction hash
     * @return exists Whether the proof exists
     * @return amountBDT Donation amount (or 0 if not exists)
     * @return regionID Region ID (or empty if not exists)
     */
    function verifyProof(bytes32 _fabricTxHash)
        external
        view
        returns (bool exists, uint256 amountBDT, string memory regionID)
    {
        FabricProof memory proof = proofs[_fabricTxHash];

        if (proof.timestamp > 0) {
            return (true, proof.amountBDT, proof.regionID);
        } else {
            return (false, 0, "");
        }
    }

    /**
     * @dev Get full proof details
     * @param _fabricTxHash Fabric transaction hash
     * @return Fabric proof struct
     */
    function getProof(bytes32 _fabricTxHash)
        external
        view
        returns (FabricProof memory)
    {
        require(proofs[_fabricTxHash].timestamp > 0, "Proof not found");
        return proofs[_fabricTxHash];
    }

    /**
     * @dev Check if a proof exists
     * @param _fabricTxHash Fabric transaction hash
     * @return Whether the proof exists
     */
    function exists(bytes32 _fabricTxHash) external view returns (bool) {
        return proofs[_fabricTxHash].timestamp > 0;
    }
}
