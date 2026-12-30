package main

// ============================================================
//   Block-Relief : FloodRelief Chaincode (Hyperledger Fabric)
//   Enhanced Version with Multi-Region + Multi-Sig Payment
//
//   NEW FEATURES:
//   - Multi-region disaster relief (5 regions)
//   - Multi-org payment approval (3-org: Govt+NGO+Bank)
//   - Private data collections for sensitive victim data
//   - Region-specific donation tracking
// ============================================================

import (
	"encoding/base64"
	"encoding/json"
	"fmt"
	"math"
	"strings"
	"time"

	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

// SmartContract is the FloodRelief chaincode
type SmartContract struct {
	contractapi.Contract
}

// ============================================================
//  STRUCTS
// ============================================================

// Region represents a disaster-affected area
type Region struct {
	RegionID       string  `json:"regionID"`
	RegionName     string  `json:"regionName"`
	TargetFundBDT  float64 `json:"targetFundBDT"`
	VictimCount    int     `json:"victimCount"`
	Distributed    bool    `json:"distributed"`
	ReservePoolBDT float64 `json:"reservePoolBDT"`
}

// Victim is an on-chain beneficiary record
type Victim struct {
	VictimID           string  `json:"victimID"`
	RegionID           string  `json:"regionID"` // NEW: region assignment
	IdentityHash       string  `json:"identityHash"`
	Name               string  `json:"name"`
	Score              float64 `json:"score"`
	AllocatedAmountBDT float64 `json:"allocatedAmountBDT"`
	ReliefAmountBDT    float64 `json:"reliefAmountBDT"`
	Paid               bool    `json:"paid"`
	Registered         bool    `json:"registered"`
	PaymentReference   string  `json:"paymentReference"`
	ReceiptHash        string  `json:"receiptHash"`
	FraudStatus        string  `json:"fraudStatus"` // NEW: VALID, SUSPICIOUS, FLAGGED
	ReviewedByAdmin    bool    `json:"reviewedByAdmin"`
	AdminReviewNote    string  `json:"adminReviewNote,omitempty"` // set by ReviewFlaggedVictim
}

// VictimPrivateData holds sensitive information (private data collection)
type VictimPrivateData struct {
	VictimID    string `json:"victimID"`
	NIDHash     string `json:"nidHash"`
	Phone       string `json:"phone"`
	BankAccount string `json:"bankAccount"`
	Address     string `json:"address"`
}

// Donation is an append-only record (avoids shared-counter MVCC conflicts)
type Donation struct {
	DonationID string  `json:"donationID"`
	RegionID   string  `json:"regionID"` // NEW: region-specific donation
	DonorID    string  `json:"donorID"`
	AmountBDT  float64 `json:"amountBDT"`
	MethodCode int     `json:"methodCode"`
	DonatedAt  string  `json:"donatedAt"`
}

// PaymentProposal requires multi-org approval before execution
type PaymentProposal struct {
	ProposalID      string          `json:"proposalID"`
	VictimID        string          `json:"victimID"`
	RegionID        string          `json:"regionID"`
	AmountBDT       float64         `json:"amountBDT"`
	Approvals       map[string]bool `json:"approvals"` // MSPID -> approved
	ApprovalCount   int             `json:"approvalCount"`
	Status          string          `json:"status"` // PENDING, APPROVED, REJECTED, EXECUTED
	ProposedAt      string          `json:"proposedAt"`
	ProposedBy      string          `json:"proposedBy"`
	ExecutedAt      string          `json:"executedAt"`
	RejectionReason string          `json:"rejectionReason"`
}

// DistributionRecord tracks finalization state (per region)
type DistributionRecord struct {
	RegionID            string  `json:"regionID"`
	TotalDistributedBDT float64 `json:"totalDistributedBDT"`
	VictimPoolBDT       float64 `json:"victimPoolBDT"`
	ReservePoolBDT      float64 `json:"reservePoolBDT"`
	Finalized           bool    `json:"finalized"`
}

// SystemConfig holds global parameters
type SystemConfig struct {
	TargetFundBDT float64 `json:"targetFundBDT"` // Global target (sum of all regions)
	Distributed   bool    `json:"distributed"`   // Global distribution flag
}

// ============================================================
//  KEY HELPERS
// ============================================================

func keyVictim(victimID string) string       { return "victim:" + victimID }
func keyIdentity(h string) string            { return "identity:" + h }
func keyDonation(id string) string           { return "donation:" + id }
func keyRegion(regionID string) string       { return "region:" + regionID }
func keyProposal(proposalID string) string   { return "proposal:" + proposalID }
func keyDistribution(regionID string) string { return "distribution:" + regionID }

const configKey = "system:config"
const privateCollection = "victimPrivateData"

// ============================================================
//  UTILITY
// ============================================================

// getConfig loads the global config or creates defaults.
// NOTE: TargetFundBDT defaults to 0 — InitializeRegion now adds each
// region's target to it (C1 follow-up), so a hard-coded non-zero default
// would double-count on a fresh network. Legacy callers that never
// initialize regions can set the target explicitly via UpdateTargetFund.
func (s *SmartContract) getConfig(ctx contractapi.TransactionContextInterface) (SystemConfig, error) {
	cfg := SystemConfig{TargetFundBDT: 0, Distributed: false}
	bytes, err := ctx.GetStub().GetState(configKey)
	if err != nil {
		return cfg, err
	}
	if bytes != nil {
		err = json.Unmarshal(bytes, &cfg)
		if err != nil {
			return cfg, err
		}
	}
	return cfg, nil
}

func (s *SmartContract) saveConfig(ctx contractapi.TransactionContextInterface, cfg SystemConfig) error {
	bytes, err := json.Marshal(cfg)
	if err != nil {
		return err
	}
	return ctx.GetStub().PutState(configKey, bytes)
}

func (s *SmartContract) getDistribution(ctx contractapi.TransactionContextInterface, regionID string) (DistributionRecord, error) {
	rec := DistributionRecord{RegionID: regionID, TotalDistributedBDT: 0, VictimPoolBDT: 0, ReservePoolBDT: 0, Finalized: false}
	bytes, err := ctx.GetStub().GetState(keyDistribution(regionID))
	if err != nil {
		return rec, err
	}
	if bytes != nil {
		err = json.Unmarshal(bytes, &rec)
		if err != nil {
			return rec, err
		}
	}
	return rec, nil
}

func (s *SmartContract) saveDistribution(ctx contractapi.TransactionContextInterface, rec DistributionRecord) error {
	bytes, err := json.Marshal(rec)
	if err != nil {
		return err
	}
	return ctx.GetStub().PutState(keyDistribution(rec.RegionID), bytes)
}

// transactionTime uses the proposal timestamp shared by all endorsers.
// It records the submitted time, not a trusted wall clock or commit time.
func transactionTime(ctx contractapi.TransactionContextInterface) (time.Time, error) {
	ts, err := ctx.GetStub().GetTxTimestamp()
	if err != nil {
		return time.Time{}, fmt.Errorf("read transaction timestamp: %w", err)
	}
	if ts == nil {
		return time.Time{}, fmt.Errorf("missing transaction timestamp")
	}
	if err := ts.CheckValid(); err != nil {
		return time.Time{}, fmt.Errorf("invalid transaction timestamp: %w", err)
	}
	return ts.AsTime().UTC(), nil
}

// emit is a small helper for chaincode events
func (s *SmartContract) emit(ctx contractapi.TransactionContextInterface, name string, payload interface{}) {
	bytes, err := json.Marshal(payload)
	if err == nil {
		_ = ctx.GetStub().SetEvent(name, bytes)
	}
}

// isAdmin validates the submitting identity is the Org1 administrator
func (s *SmartContract) isAdmin(ctx contractapi.TransactionContextInterface) (bool, error) {
	cid := ctx.GetClientIdentity()
	id, err := cid.GetID()
	if err != nil {
		return false, err
	}
	mspid, err := cid.GetMSPID()
	if err != nil {
		return false, err
	}
	decoded := id
	if raw, err := base64.StdEncoding.DecodeString(id); err == nil {
		decoded = string(raw)
	}
	lower := strings.ToLower(decoded)
	isAdminCert := strings.Contains(lower, "ou=admin") ||
		strings.Contains(lower, "cn=admin@org1.example.com")
	return mspid == "Org1MSP" && isAdminCert, nil
}

// getCallerMSP returns the caller's organization MSPID
func (s *SmartContract) getCallerMSP(ctx contractapi.TransactionContextInterface) (string, error) {
	return ctx.GetClientIdentity().GetMSPID()
}

// ============================================================
//  SECTION: REGION MANAGEMENT
// ============================================================

// InitializeRegion creates a new disaster region
func (s *SmartContract) InitializeRegion(ctx contractapi.TransactionContextInterface,
	regionID string, regionName string, targetFundBDT float64) error {

	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can initialize regions")
	}
	if targetFundBDT <= 0 {
		return fmt.Errorf("Target fund must be > 0")
	}

	// Keep SystemConfig.TargetFundBDT in sync (C1 follow-up): it is the
	// denominator of GetFundProgress. Previously only region keys were
	// written, so the global target stayed at the default 1,000,000 even if
	// the per-region targets summed to something else.
	cfg, err := s.getConfig(ctx)
	if err != nil {
		return err
	}
	cfg.TargetFundBDT += targetFundBDT

	// Check if region already exists
	existing, err := ctx.GetStub().GetState(keyRegion(regionID))
	if err != nil {
		return err
	}
	if existing != nil {
		return fmt.Errorf("Region %s already exists", regionID)
	}

	region := Region{
		RegionID:       regionID,
		RegionName:     regionName,
		TargetFundBDT:  targetFundBDT,
		VictimCount:    0,
		Distributed:    false,
		ReservePoolBDT: 0,
	}

	bytes, err := json.Marshal(region)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyRegion(regionID), bytes)
	if err != nil {
		return err
	}

	if err := s.saveConfig(ctx, cfg); err != nil {
		return err
	}

	s.emit(ctx, "RegionInitialized", map[string]interface{}{
		"regionID": regionID, "regionName": regionName, "targetFundBDT": targetFundBDT,
	})
	return nil
}

// GetRegion retrieves a region's data
func (s *SmartContract) GetRegion(ctx contractapi.TransactionContextInterface, regionID string) (string, error) {
	bytes, err := ctx.GetStub().GetState(keyRegion(regionID))
	if err != nil {
		return "", err
	}
	if bytes == nil {
		return "", fmt.Errorf("Region %s not found", regionID)
	}

	var region Region
	if err := json.Unmarshal(bytes, &region); err != nil {
		return "", err
	}

	// Compute real-time donated amount for this region
	donated, err := s.totalDonatedForRegion(ctx, regionID)
	if err != nil {
		return "", err
	}

	// Live victim count via range-query (MVCC-safe, M5)
	victimCount, err := s.countVictimsInRegion(ctx, regionID)
	if err != nil {
		return "", err
	}

	result := map[string]interface{}{
		"regionID":        region.RegionID,
		"regionName":      region.RegionName,
		"targetFundBDT":   region.TargetFundBDT,
		"totalDonatedBDT": donated,
		"victimCount":     victimCount,
		"distributed":     region.Distributed,
		"reservePoolBDT":  region.ReservePoolBDT,
	}

	resultBytes, err := json.Marshal(result)
	if err != nil {
		return "", err
	}
	return string(resultBytes), nil
}

// GetAllRegions retrieves all regions
func (s *SmartContract) GetAllRegions(ctx contractapi.TransactionContextInterface) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("region:", "region;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()

	regions := []map[string]interface{}{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		var region Region
		if err := json.Unmarshal(kv.Value, &region); err != nil {
			return "", err
		}

		// Compute real-time donated amount
		donated, err := s.totalDonatedForRegion(ctx, region.RegionID)
		if err != nil {
			return "", err
		}

		// Live victim count via range-query (MVCC-safe, M5)
		victimCount, err := s.countVictimsInRegion(ctx, region.RegionID)
		if err != nil {
			return "", err
		}

		regions = append(regions, map[string]interface{}{
			"regionID":        region.RegionID,
			"regionName":      region.RegionName,
			"targetFundBDT":   region.TargetFundBDT,
			"totalDonatedBDT": donated,
			"victimCount":     victimCount,
			"distributed":     region.Distributed,
			"reservePoolBDT":  region.ReservePoolBDT,
		})
	}

	bytes, err := json.Marshal(regions)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// ============================================================
//  SECTION: ADMIN - REGISTER VICTIM
// ============================================================

// RegisterVictim registers a verified affected person on-chain (public data)
func (s *SmartContract) RegisterVictim(ctx contractapi.TransactionContextInterface,
	victimID string, regionID string, identityHash string, name string,
	score float64, allocatedAmountBDT float64, fraudStatus string) error {

	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can register victims")
	}
	if score <= 0 {
		return fmt.Errorf("Score must be > 0")
	}
	if allocatedAmountBDT <= 0 {
		return fmt.Errorf("Allocated amount must be > 0")
	}

	// Verify region exists
	regionBytes, err := ctx.GetStub().GetState(keyRegion(regionID))
	if err != nil {
		return err
	}
	if regionBytes == nil {
		return fmt.Errorf("Region %s does not exist", regionID)
	}

	cfg, err := s.getConfig(ctx)
	if err != nil {
		return err
	}
	if cfg.Distributed {
		return fmt.Errorf("Distribution already done")
	}

	// Prevent overwriting an existing victimID
	existing, err := ctx.GetStub().GetState(keyVictim(victimID))
	if err != nil {
		return err
	}
	if existing != nil {
		return fmt.Errorf("Victim ID %s already registered", victimID)
	}

	// Duplicate identity protection
	exists, err := ctx.GetStub().GetState(keyIdentity(identityHash))
	if err != nil {
		return err
	}
	if exists != nil {
		return fmt.Errorf("Duplicate victim identity")
	}

	// Store identity hash to prevent re-use
	err = ctx.GetStub().PutState(keyIdentity(identityHash), []byte("1"))
	if err != nil {
		return err
	}

	victim := Victim{
		VictimID:           victimID,
		RegionID:           regionID,
		IdentityHash:       identityHash,
		Name:               name,
		Score:              score,
		AllocatedAmountBDT: allocatedAmountBDT,
		ReliefAmountBDT:    0,
		Paid:               false,
		Registered:         true,
		PaymentReference:   "",
		ReceiptHash:        "",
		FraudStatus:        fraudStatus,
		ReviewedByAdmin:    false,
	}
	bytes, err := json.Marshal(victim)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyVictim(victimID), bytes)
	if err != nil {
		return err
	}

	// NOTE (Phase 1.1 / M5): we intentionally do NOT increment region.VictimCount.
	// That was a read-modify-write on a shared key → MVCC write conflicts at scale.
	// Live victimCount is now computed by range-query (countVictimsInRegion) in
	// GetRegion / GetAllRegions. MVCC-safe (same pattern as donations).

	s.emit(ctx, "VictimRegistered", map[string]string{
		"victimID": victimID, "regionID": regionID, "identityHash": identityHash, "fraudStatus": fraudStatus,
	})
	return nil
}

// RecalculateRegionAllocations keeps score-weighted relief allocations valid
// when volunteers add beneficiaries incrementally. It may only run before a
// region is finalized. The final victim receives the rounding remainder so the
// stored allocations sum exactly to 90% of the region target.
func (s *SmartContract) RecalculateRegionAllocations(ctx contractapi.TransactionContextInterface,
	regionID string) error {
	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can recalculate allocations")
	}

	regionBytes, err := ctx.GetStub().GetState(keyRegion(regionID))
	if err != nil {
		return err
	}
	if regionBytes == nil {
		return fmt.Errorf("Region %s does not exist", regionID)
	}
	var region Region
	if err := json.Unmarshal(regionBytes, &region); err != nil {
		return err
	}
	if region.Distributed {
		return fmt.Errorf("Distribution already finalized for region %s", regionID)
	}

	iterator, err := ctx.GetStub().GetStateByRange("victim:", "victim;")
	if err != nil {
		return err
	}
	var victims []Victim
	var keys []string
	var scoreTotal float64
	for iterator.HasNext() {
		kv, nextErr := iterator.Next()
		if nextErr != nil {
			iterator.Close()
			return nextErr
		}
		var victim Victim
		if err := json.Unmarshal(kv.Value, &victim); err != nil {
			iterator.Close()
			return err
		}
		if victim.RegionID == regionID {
			victims = append(victims, victim)
			keys = append(keys, kv.Key)
			scoreTotal += victim.Score
		}
	}
	if err := iterator.Close(); err != nil {
		return err
	}
	if len(victims) == 0 || scoreTotal <= 0 {
		return fmt.Errorf("No scored victims registered in region %s", regionID)
	}

	pool := math.Round(region.TargetFundBDT*0.90*100) / 100
	allocated := 0.0
	for i := range victims {
		amount := 0.0
		if i == len(victims)-1 {
			amount = math.Round((pool-allocated)*100) / 100
		} else {
			amount = math.Round((pool*(victims[i].Score/scoreTotal))*100) / 100
			allocated += amount
		}
		victims[i].AllocatedAmountBDT = amount
		bytes, marshalErr := json.Marshal(victims[i])
		if marshalErr != nil {
			return marshalErr
		}
		if putErr := ctx.GetStub().PutState(keys[i], bytes); putErr != nil {
			return putErr
		}
	}

	s.emit(ctx, "RegionAllocationsRecalculated", map[string]string{
		"regionID": regionID,
		"victims":  fmt.Sprintf("%d", len(victims)),
		"poolBDT":  fmt.Sprintf("%.2f", pool),
	})
	return nil
}

// RegisterVictimPrivateData stores sensitive victim information in private data collection
// Only Org1 (Govt) and Org2 (NGO) can access this data
func (s *SmartContract) RegisterVictimPrivateData(ctx contractapi.TransactionContextInterface,
	victimID string, nidHash string, phone string, bankAccount string, address string) error {

	// Only Org1 or Org2 can store private data
	mspID, err := s.getCallerMSP(ctx)
	if err != nil {
		return err
	}
	if mspID != "Org1MSP" && mspID != "Org2MSP" {
		return fmt.Errorf("Only Org1 or Org2 can register private data")
	}

	privateData := VictimPrivateData{
		VictimID:    victimID,
		NIDHash:     nidHash,
		Phone:       phone,
		BankAccount: bankAccount,
		Address:     address,
	}

	bytes, err := json.Marshal(privateData)
	if err != nil {
		return err
	}

	// Store in private data collection
	err = ctx.GetStub().PutPrivateData(privateCollection, keyVictim(victimID), bytes)
	if err != nil {
		return err
	}

	return nil
}

// GetVictimPrivateData retrieves sensitive victim data (Org1/Org2 only)
func (s *SmartContract) GetVictimPrivateData(ctx contractapi.TransactionContextInterface, victimID string) (string, error) {
	// Only Org1 or Org2 can read private data
	mspID, err := s.getCallerMSP(ctx)
	if err != nil {
		return "", err
	}
	if mspID != "Org1MSP" && mspID != "Org2MSP" {
		return "", fmt.Errorf("Only Org1 or Org2 can access private data")
	}

	bytes, err := ctx.GetStub().GetPrivateData(privateCollection, keyVictim(victimID))
	if err != nil {
		return "", err
	}
	if bytes == nil {
		return "", fmt.Errorf("Private data for victim %s not found", victimID)
	}

	return string(bytes), nil
}

// ============================================================
//  SECTION: DONATIONS
// ============================================================

// Donate records a donation (append-only, no shared-counter write)
func (s *SmartContract) Donate(ctx contractapi.TransactionContextInterface, amountBDT float64) error {
	return s.DonateWithReference(ctx, "", "", amountBDT, 0)
}

// DonateToRegion records a donation to a specific region
func (s *SmartContract) DonateToRegion(ctx contractapi.TransactionContextInterface,
	regionID string, amountBDT float64) error {
	return s.DonateWithReference(ctx, "", regionID, amountBDT, 0)
}

// DonateWithReference records a simulated gateway donation (bKash/Nagad/...)
// Uses an append-only record so parallel transactions do not conflict
// on a shared "total donated" counter (MVCC safe).
func (s *SmartContract) DonateWithReference(ctx contractapi.TransactionContextInterface,
	donationID string, regionID string, amountBDT float64, paymentMethod int) error {

	if amountBDT <= 0 {
		return fmt.Errorf("Amount BDT must be > 0")
	}
	if paymentMethod < 0 || paymentMethod > 4 {
		return fmt.Errorf("Invalid payment method")
	}

	// Verify region exists if specified
	if regionID != "" {
		regionBytes, err := ctx.GetStub().GetState(keyRegion(regionID))
		if err != nil {
			return err
		}
		if regionBytes == nil {
			return fmt.Errorf("Region %s does not exist", regionID)
		}
	}

	cfg, err := s.getConfig(ctx)
	if err != nil {
		return err
	}
	if cfg.Distributed {
		return fmt.Errorf("Distribution already done")
	}

	// Unique key: use provided donationID (if any) else the txid
	unique := donationID
	if unique == "" {
		unique = ctx.GetStub().GetTxID()
	}

	// Re-use protection
	if donationID != "" {
		exists, err := ctx.GetStub().GetState(keyDonation(donationID))
		if err != nil {
			return err
		}
		if exists != nil {
			return fmt.Errorf("Donation ref already used")
		}
	}

	donorID, err := ctx.GetClientIdentity().GetID()
	if err != nil {
		return err
	}

	at, err := transactionTime(ctx)
	if err != nil {
		return err
	}
	donation := Donation{
		DonationID: unique,
		RegionID:   regionID,
		DonorID:    donorID,
		AmountBDT:  amountBDT,
		MethodCode: paymentMethod,
		DonatedAt:  at.Format(time.RFC3339),
	}
	bytes, err := json.Marshal(donation)
	if err != nil {
		return err
	}
	if err := ctx.GetStub().PutState(keyDonation(unique), bytes); err != nil {
		return err
	}
	s.emit(ctx, "DonationRecorded", map[string]interface{}{
		"donationID": unique, "regionID": regionID, "amountBDT": amountBDT, "methodCode": paymentMethod,
	})
	return nil
}

// totalDonated sums all donation records via range query (MVCC safe)
func (s *SmartContract) totalDonated(ctx contractapi.TransactionContextInterface) (float64, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("donation:", "donation;")
	if err != nil {
		return 0, err
	}
	defer resultsIterator.Close()
	total := float64(0)
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return 0, err
		}
		d := new(Donation)
		if err := json.Unmarshal(kv.Value, d); err != nil {
			return 0, err
		}
		total += d.AmountBDT
	}
	return total, nil
}

// totalDonatedForRegion sums donations for a specific region
func (s *SmartContract) totalDonatedForRegion(ctx contractapi.TransactionContextInterface, regionID string) (float64, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("donation:", "donation;")
	if err != nil {
		return 0, err
	}
	defer resultsIterator.Close()
	total := float64(0)
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return 0, err
		}
		d := new(Donation)
		if err := json.Unmarshal(kv.Value, d); err != nil {
			return 0, err
		}
		if d.RegionID == regionID {
			total += d.AmountBDT
		}
	}
	return total, nil
}

// GetAllDonations returns every on-chain donation
func (s *SmartContract) GetAllDonations(ctx contractapi.TransactionContextInterface) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("donation:", "donation;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()
	donations := []Donation{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		d := new(Donation)
		if err := json.Unmarshal(kv.Value, d); err != nil {
			return "", err
		}
		donations = append(donations, *d)
	}
	bytes, err := json.Marshal(donations)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// GetRegionDonations returns donations for a specific region
func (s *SmartContract) GetRegionDonations(ctx contractapi.TransactionContextInterface, regionID string) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("donation:", "donation;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()
	donations := []Donation{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		d := new(Donation)
		if err := json.Unmarshal(kv.Value, d); err != nil {
			return "", err
		}
		if d.RegionID == regionID {
			donations = append(donations, *d)
		}
	}
	bytes, err := json.Marshal(donations)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// ============================================================
//  SECTION: MULTI-ORG MULTI-SIGNATURE PAYMENT APPROVAL
// ============================================================

// ProposeVictimPayment creates a payment proposal requiring multi-org approval
func (s *SmartContract) ProposeVictimPayment(ctx contractapi.TransactionContextInterface,
	victimID string, amountBDT float64) error {

	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can propose payments")
	}

	if amountBDT <= 0 {
		return fmt.Errorf("Payment amount must be > 0")
	}

	// Verify victim exists
	victimBytes, err := ctx.GetStub().GetState(keyVictim(victimID))
	if err != nil {
		return err
	}
	if victimBytes == nil {
		return fmt.Errorf("Victim %s not found", victimID)
	}

	var victim Victim
	if err := json.Unmarshal(victimBytes, &victim); err != nil {
		return err
	}

	if victim.Paid {
		return fmt.Errorf("Victim %s already paid", victimID)
	}

	// s10 hardening: a proposal can only request the victim's exact
	// allocated amount (±0.01) — otherwise 2 approvals could disburse an
	// arbitrary sum far outside the allocation plan.
	if math.Abs(amountBDT-victim.AllocatedAmountBDT) > 0.01 {
		return fmt.Errorf("Proposal amount %.2f does not match allocated %.2f for %s",
			amountBDT, victim.AllocatedAmountBDT, victimID)
	}

	// ML fraud gate (s10): a FLAGGED victim must pass explicit admin review
	// (ReviewFlaggedVictim) before it can enter the multi-sig payment flow.
	// Otherwise fraudStatus is advisory-only and 2 approvals can pay a
	// known-flagged beneficiary.
	if strings.EqualFold(victim.FraudStatus, "FLAGGED") && !victim.ReviewedByAdmin {
		return fmt.Errorf("Victim %s is FLAGGED by the ML fraud detector — admin review required before payment", victimID)
	}

	// Check if distribution is finalized for this region
	distRec, err := s.getDistribution(ctx, victim.RegionID)
	if err != nil {
		return err
	}
	if !distRec.Finalized {
		return fmt.Errorf("Distribution not finalized for region %s", victim.RegionID)
	}

	at, err := transactionTime(ctx)
	if err != nil {
		return err
	}
	// Preserve the existing PAY-<victim>-<seconds> client contract.
	proposalID := fmt.Sprintf("PAY-%s-%d", victimID, at.Unix())

	// Check if proposal already exists
	existing, err := ctx.GetStub().GetState(keyProposal(proposalID))
	if err != nil {
		return err
	}
	if existing != nil {
		return fmt.Errorf("Proposal %s already exists", proposalID)
	}

	proposerID, err := ctx.GetClientIdentity().GetID()
	if err != nil {
		return err
	}

	proposal := PaymentProposal{
		ProposalID:      proposalID,
		VictimID:        victimID,
		RegionID:        victim.RegionID,
		AmountBDT:       amountBDT,
		Approvals:       make(map[string]bool),
		ApprovalCount:   0,
		Status:          "PENDING",
		ProposedAt:      at.Format(time.RFC3339),
		ProposedBy:      proposerID,
		ExecutedAt:      "",
		RejectionReason: "",
	}

	bytes, err := json.Marshal(proposal)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyProposal(proposalID), bytes)
	if err != nil {
		return err
	}

	s.emit(ctx, "PaymentProposed", map[string]interface{}{
		"proposalID": proposalID, "victimID": victimID, "amountBDT": amountBDT,
	})
	return nil
}

// ApprovePayment allows an organization to approve a payment proposal
// Requires 2 out of 3 orgs (Org1, Org2, Org3) to approve
func (s *SmartContract) ApprovePayment(ctx contractapi.TransactionContextInterface, proposalID string) error {
	// Get caller's MSPID
	mspID, err := s.getCallerMSP(ctx)
	if err != nil {
		return err
	}

	// Only Org1, Org2, Org3 can approve
	if mspID != "Org1MSP" && mspID != "Org2MSP" && mspID != "Org3MSP" {
		return fmt.Errorf("Only Org1, Org2, or Org3 can approve payments")
	}

	// Load proposal
	proposalBytes, err := ctx.GetStub().GetState(keyProposal(proposalID))
	if err != nil {
		return err
	}
	if proposalBytes == nil {
		return fmt.Errorf("Proposal %s not found", proposalID)
	}

	var proposal PaymentProposal
	if err := json.Unmarshal(proposalBytes, &proposal); err != nil {
		return err
	}

	if proposal.Status != "PENDING" {
		return fmt.Errorf("Proposal is not pending (status: %s)", proposal.Status)
	}

	// Check if this org already approved
	if proposal.Approvals[mspID] {
		return fmt.Errorf("%s already approved this proposal", mspID)
	}

	// Add approval
	proposal.Approvals[mspID] = true
	proposal.ApprovalCount++

	// If 2 out of 3 approvals reached, mark as APPROVED
	if proposal.ApprovalCount >= 2 {
		proposal.Status = "APPROVED"
	}

	// Save updated proposal
	bytes, err := json.Marshal(proposal)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyProposal(proposalID), bytes)
	if err != nil {
		return err
	}

	s.emit(ctx, "PaymentApproved", map[string]interface{}{
		"proposalID": proposalID, "approvedBy": mspID, "approvalCount": proposal.ApprovalCount, "status": proposal.Status,
	})
	return nil
}

// RejectPayment allows an organization to reject a payment proposal
func (s *SmartContract) RejectPayment(ctx contractapi.TransactionContextInterface, proposalID string, reason string) error {
	// Get caller's MSPID
	mspID, err := s.getCallerMSP(ctx)
	if err != nil {
		return err
	}

	// Only Org1, Org2, Org3 can reject
	if mspID != "Org1MSP" && mspID != "Org2MSP" && mspID != "Org3MSP" {
		return fmt.Errorf("Only Org1, Org2, or Org3 can reject payments")
	}

	// Load proposal
	proposalBytes, err := ctx.GetStub().GetState(keyProposal(proposalID))
	if err != nil {
		return err
	}
	if proposalBytes == nil {
		return fmt.Errorf("Proposal %s not found", proposalID)
	}

	var proposal PaymentProposal
	if err := json.Unmarshal(proposalBytes, &proposal); err != nil {
		return err
	}

	if proposal.Status != "PENDING" {
		return fmt.Errorf("Proposal is not pending (status: %s)", proposal.Status)
	}

	// Mark as rejected
	proposal.Status = "REJECTED"
	if reason == "" {
		reason = "No reason provided"
	}
	proposal.RejectionReason = reason

	// Save updated proposal
	bytes, err := json.Marshal(proposal)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyProposal(proposalID), bytes)
	if err != nil {
		return err
	}

	s.emit(ctx, "PaymentRejected", map[string]interface{}{
		"proposalID": proposalID, "rejectedBy": mspID, "reason": reason,
	})
	return nil
}

// ExecutePayment executes an approved payment proposal
func (s *SmartContract) ExecutePayment(ctx contractapi.TransactionContextInterface, proposalID string, receiptHash string) error {
	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can execute payments")
	}

	// Load proposal
	proposalBytes, err := ctx.GetStub().GetState(keyProposal(proposalID))
	if err != nil {
		return err
	}
	if proposalBytes == nil {
		return fmt.Errorf("Proposal %s not found", proposalID)
	}

	var proposal PaymentProposal
	if err := json.Unmarshal(proposalBytes, &proposal); err != nil {
		return err
	}

	if proposal.Status != "APPROVED" {
		return fmt.Errorf("Proposal is not approved (status: %s)", proposal.Status)
	}

	// Load victim
	victimBytes, err := ctx.GetStub().GetState(keyVictim(proposal.VictimID))
	if err != nil {
		return err
	}
	if victimBytes == nil {
		return fmt.Errorf("Victim %s not found", proposal.VictimID)
	}

	var victim Victim
	if err := json.Unmarshal(victimBytes, &victim); err != nil {
		return err
	}

	// PHASE-2 FIX (double-pay race): flip the proposal to EXECUTED BEFORE
	// marking the victim paid. If two ExecutePayment txs for the same
	// proposal race, both initially read status==APPROVED; only the first
	// committer wins the proposal-key write, the other fails at commit with
	// an MVCC conflict — so the victim can never be paid twice. (The old
	// order marked the victim paid first, so the losing tx would abort AFTER
	// the payment already appeared committed to clients.)
	at, err := transactionTime(ctx)
	if err != nil {
		return err
	}
	proposal.Status = "EXECUTED"
	proposal.ExecutedAt = at.Format(time.RFC3339)

	proposalBytes, err = json.Marshal(proposal)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyProposal(proposalID), proposalBytes)
	if err != nil {
		return err
	}

	// Mark victim as paid
	victim.Paid = true
	victim.ReliefAmountBDT = proposal.AmountBDT
	victim.PaymentReference = proposalID
	victim.ReceiptHash = receiptHash

	victimBytes, err = json.Marshal(victim)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyVictim(proposal.VictimID), victimBytes)
	if err != nil {
		return err
	}

	s.emit(ctx, "PaymentExecuted", map[string]interface{}{
		"proposalID": proposalID, "victimID": proposal.VictimID, "amountBDT": proposal.AmountBDT, "receiptHash": receiptHash,
	})
	return nil
}

// GetPaymentProposal retrieves a payment proposal
func (s *SmartContract) GetPaymentProposal(ctx contractapi.TransactionContextInterface, proposalID string) (string, error) {
	bytes, err := ctx.GetStub().GetState(keyProposal(proposalID))
	if err != nil {
		return "", err
	}
	if bytes == nil {
		return "", fmt.Errorf("Proposal %s not found", proposalID)
	}
	return string(bytes), nil
}

// GetPendingProposals returns all pending payment proposals
func (s *SmartContract) GetPendingProposals(ctx contractapi.TransactionContextInterface) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("proposal:", "proposal;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()

	proposals := []PaymentProposal{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		var proposal PaymentProposal
		if err := json.Unmarshal(kv.Value, &proposal); err != nil {
			return "", err
		}
		if proposal.Status == "PENDING" {
			proposals = append(proposals, proposal)
		}
	}

	bytes, err := json.Marshal(proposals)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// ============================================================
//  SECTION: ADMIN - FINALIZE DISTRIBUTION (PER REGION)
// ============================================================

// FinalizeRegionDistribution marks victims in a region as ready for payment
func (s *SmartContract) FinalizeRegionDistribution(ctx contractapi.TransactionContextInterface, regionID string) error {
	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can finalize distribution")
	}

	// Load region
	regionBytes, err := ctx.GetStub().GetState(keyRegion(regionID))
	if err != nil {
		return err
	}
	if regionBytes == nil {
		return fmt.Errorf("Region %s not found", regionID)
	}

	var region Region
	if err := json.Unmarshal(regionBytes, &region); err != nil {
		return err
	}

	if region.Distributed {
		return fmt.Errorf("Region %s already finalized", regionID)
	}

	// Check if target reached
	donated, err := s.totalDonatedForRegion(ctx, regionID)
	if err != nil {
		return err
	}
	if donated < region.TargetFundBDT {
		return fmt.Errorf("Target fund not reached for region %s (%.2f / %.2f)", regionID, donated, region.TargetFundBDT)
	}

	// Count victims in region
	victimCount, err := s.countVictimsInRegion(ctx, regionID)
	if err != nil {
		return err
	}
	if victimCount == 0 {
		return fmt.Errorf("No victims registered in region %s", regionID)
	}

	// Reserve 10% of the target; victim pool = 90% of the target
	victimPool := region.TargetFundBDT * 0.90
	reservePool := donated - victimPool
	if reservePool < 0 {
		// donated can only exceed the target by donation rounding, but never
		// leave a negative reserve on the ledger.
		reservePool = 0
	}

	// Validate allocations
	allocated, err := s.sumAllocationsForRegion(ctx, regionID)
	if err != nil {
		return err
	}
	if math.Abs(allocated-victimPool) > 0.01 {
		return fmt.Errorf("Allocation mismatch for region %s: allocations %.2f != victim pool %.2f",
			regionID, allocated, victimPool)
	}

	// Create distribution record
	rec := DistributionRecord{
		RegionID:            regionID,
		TotalDistributedBDT: victimPool,
		VictimPoolBDT:       victimPool,
		ReservePoolBDT:      reservePool,
		Finalized:           true,
	}

	if err := s.saveDistribution(ctx, rec); err != nil {
		return err
	}

	// Update region
	region.Distributed = true
	region.ReservePoolBDT = reservePool
	regionBytes, err = json.Marshal(region)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyRegion(regionID), regionBytes)
	if err != nil {
		return err
	}

	s.emit(ctx, "RegionDistributionFinalized", map[string]interface{}{
		"regionID": regionID, "victimPool": victimPool, "reservePool": reservePool,
	})
	return nil
}

// FinalizeDistribution - global finalization (backward compatibility)
func (s *SmartContract) FinalizeDistribution(ctx contractapi.TransactionContextInterface) error {
	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can finalize distribution")
	}

	cfg, err := s.getConfig(ctx)
	if err != nil {
		return err
	}
	if cfg.Distributed {
		return fmt.Errorf("Already finalized globally")
	}

	// Finalize all regions
	resultsIterator, err := ctx.GetStub().GetStateByRange("region:", "region;")
	if err != nil {
		return err
	}
	defer resultsIterator.Close()

	// Finalize ALL regions — fail-fast (Phase 1.1 / C1).
	// Previously per-region errors were swallowed (fmt.Printf + continue) and
	// distributed=true was set anyway → silently broken state (0 distributed,
	// 0 reserve) while the flag said "finalized".
	errors_ := []string{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return err
		}
		var region Region
		if err := json.Unmarshal(kv.Value, &region); err != nil {
			return err
		}

		if !region.Distributed {
			err := s.FinalizeRegionDistribution(ctx, region.RegionID)
			if err != nil {
				errors_ = append(errors_, fmt.Sprintf("%s (%v)", region.RegionID, err))
			}
		}
	}

	if len(errors_) > 0 {
		return fmt.Errorf("Failed to finalize distribution for region(s): %s", strings.Join(errors_, "; "))
	}

	// Mark global distribution as done
	cfg.Distributed = true
	if err := s.saveConfig(ctx, cfg); err != nil {
		return err
	}

	s.emit(ctx, "GlobalDistributionFinalized", map[string]string{"status": "completed"})
	return nil
}

// ============================================================
//  SECTION: QUERY FUNCTIONS
// ============================================================

// GetVictim retrieves a victim's public data
func (s *SmartContract) GetVictim(ctx contractapi.TransactionContextInterface, victimID string) (string, error) {
	bytes, err := ctx.GetStub().GetState(keyVictim(victimID))
	if err != nil {
		return "", err
	}
	if bytes == nil {
		return "", fmt.Errorf("Victim %s not found", victimID)
	}
	return string(bytes), nil
}

// GetAllVictims returns all registered victims (public data only)
func (s *SmartContract) GetAllVictims(ctx contractapi.TransactionContextInterface) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("victim:", "victim;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()

	victims := []Victim{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		v := new(Victim)
		if err := json.Unmarshal(kv.Value, v); err != nil {
			return "", err
		}
		victims = append(victims, *v)
	}

	bytes, err := json.Marshal(victims)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// GetRegionVictims returns all victims in a specific region
func (s *SmartContract) GetRegionVictims(ctx contractapi.TransactionContextInterface, regionID string) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("victim:", "victim;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()

	victims := []Victim{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		v := new(Victim)
		if err := json.Unmarshal(kv.Value, v); err != nil {
			return "", err
		}
		if v.RegionID == regionID {
			victims = append(victims, *v)
		}
	}

	bytes, err := json.Marshal(victims)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// GetContractStats returns system-wide statistics
func (s *SmartContract) GetContractStats(ctx contractapi.TransactionContextInterface) (string, error) {
	cfg, err := s.getConfig(ctx)
	if err != nil {
		return "", err
	}

	victimCount, err := s.countVictims(ctx)
	if err != nil {
		return "", err
	}

	donated, err := s.totalDonated(ctx)
	if err != nil {
		return "", err
	}

	totalDistributed := float64(0)
	totalReserve := float64(0)

	// Sum across all regions
	resultsIterator, err := ctx.GetStub().GetStateByRange("region:", "region;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()

	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		var region Region
		if err := json.Unmarshal(kv.Value, &region); err != nil {
			return "", err
		}

		distRec, err := s.getDistribution(ctx, region.RegionID)
		if err == nil && distRec.Finalized {
			totalDistributed += distRec.TotalDistributedBDT
			totalReserve += distRec.ReservePoolBDT
		}
	}

	stats := map[string]interface{}{
		"victimCount":      victimCount,
		"totalDonatedBDT":  donated,
		"targetFundBDT":    cfg.TargetFundBDT,
		"totalDistributed": totalDistributed,
		"reservePool":      totalReserve,
		"distributed":      cfg.Distributed,
		"finalized":        cfg.Distributed,
	}

	bytes, err := json.Marshal(stats)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// GetFundProgress returns donation progress
func (s *SmartContract) GetFundProgress(ctx contractapi.TransactionContextInterface) (string, error) {
	cfg, err := s.getConfig(ctx)
	if err != nil {
		return "", err
	}

	donated, err := s.totalDonated(ctx)
	if err != nil {
		return "", err
	}

	progress := map[string]interface{}{
		"donated": donated,
		"target":  cfg.TargetFundBDT,
		"reached": cfg.TargetFundBDT > 0 && donated >= cfg.TargetFundBDT,
	}
	if cfg.TargetFundBDT > 0 {
		progress["percent"] = (donated / cfg.TargetFundBDT) * 100
	} else {
		progress["percent"] = float64(0)
	}

	bytes, err := json.Marshal(progress)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// GetDistributionProgress returns distribution status per region
func (s *SmartContract) GetDistributionProgress(ctx contractapi.TransactionContextInterface) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("distribution:", "distribution;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()

	distributions := []DistributionRecord{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		var dist DistributionRecord
		if err := json.Unmarshal(kv.Value, &dist); err != nil {
			return "", err
		}
		distributions = append(distributions, dist)
	}

	bytes, err := json.Marshal(distributions)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// ============================================================
//  HELPER FUNCTIONS
// ============================================================

func (s *SmartContract) countVictims(ctx contractapi.TransactionContextInterface) (int, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("victim:", "victim;")
	if err != nil {
		return 0, err
	}
	defer resultsIterator.Close()
	count := 0
	for resultsIterator.HasNext() {
		_, err := resultsIterator.Next()
		if err != nil {
			return 0, err
		}
		count++
	}
	return count, nil
}

func (s *SmartContract) countVictimsInRegion(ctx contractapi.TransactionContextInterface, regionID string) (int, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("victim:", "victim;")
	if err != nil {
		return 0, err
	}
	defer resultsIterator.Close()
	count := 0
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return 0, err
		}
		v := new(Victim)
		if err := json.Unmarshal(kv.Value, v); err != nil {
			return 0, err
		}
		if v.RegionID == regionID {
			count++
		}
	}
	return count, nil
}

func (s *SmartContract) sumAllocations(ctx contractapi.TransactionContextInterface) (float64, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("victim:", "victim;")
	if err != nil {
		return 0, err
	}
	defer resultsIterator.Close()
	total := float64(0)
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return 0, err
		}
		v := new(Victim)
		if err := json.Unmarshal(kv.Value, v); err != nil {
			return 0, err
		}
		total += v.AllocatedAmountBDT
	}
	return total, nil
}

func (s *SmartContract) sumAllocationsForRegion(ctx contractapi.TransactionContextInterface, regionID string) (float64, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("victim:", "victim;")
	if err != nil {
		return 0, err
	}
	defer resultsIterator.Close()
	total := float64(0)
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return 0, err
		}
		v := new(Victim)
		if err := json.Unmarshal(kv.Value, v); err != nil {
			return 0, err
		}
		if v.RegionID == regionID {
			total += v.AllocatedAmountBDT
		}
	}
	return total, nil
}

// ============================================================
//  SECTION: BACKWARD COMPATIBILITY FUNCTIONS
// ============================================================

// RecordVictimPayment - LEGACY direct-pay path, audit-hardened (s10).
// Kept because fabric_distribute.py --no-multisig (the documented baseline
// mode) calls it. It is NO LONGER a silent multi-sig bypass:
//   - only allowed after the victim's region is finalized,
//   - only for the victim's exact allocated amount (±0.01),
//   - never for an already-paid victim (blocks double pay),
//   - never without a receipt hash,
// and every call emits VictimPaymentRecorded with legacy:true so auditors
// can distinguish direct payments from the 2-of-3 multi-sig flow.
func (s *SmartContract) RecordVictimPayment(ctx contractapi.TransactionContextInterface,
	victimID string, amountBDT float64, paymentReference string, receiptHash string) error {

	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can record payment")
	}
	if amountBDT <= 0 {
		return fmt.Errorf("Payment amount must be > 0")
	}
	if receiptHash == "" {
		return fmt.Errorf("Receipt hash required for direct payment")
	}

	victimBytes, err := ctx.GetStub().GetState(keyVictim(victimID))
	if err != nil {
		return err
	}
	if victimBytes == nil {
		return fmt.Errorf("Victim %s not found", victimID)
	}

	var victim Victim
	if err := json.Unmarshal(victimBytes, &victim); err != nil {
		return err
	}

	// Double-pay protection: blocks both a repeat direct payment AND a
	// direct payment after the victim was already paid via multi-sig.
	if victim.Paid {
		return fmt.Errorf("Victim %s already paid", victimID)
	}

	// Same ML fraud gate as the multi-sig path (s10): an unreviewed FLAGGED
	// victim cannot be paid through ANY path, direct or multi-sig.
	if strings.EqualFold(victim.FraudStatus, "FLAGGED") && !victim.ReviewedByAdmin {
		return fmt.Errorf("Victim %s is FLAGGED by the ML fraud detector — admin review required before payment", victimID)
	}

	// Direct payments are only allowed once the region's fund math has
	// been finalized (same precondition as the multi-sig flow).
	distRec, err := s.getDistribution(ctx, victim.RegionID)
	if err != nil {
		return err
	}
	if !distRec.Finalized {
		return fmt.Errorf("Distribution not finalized for region %s", victim.RegionID)
	}

	// A direct payment can only disburse exactly the allocated amount —
	// otherwise the legacy path could pay arbitrary sums off-plan.
	if math.Abs(amountBDT-victim.AllocatedAmountBDT) > 0.01 {
		return fmt.Errorf("Direct payment %.2f does not match allocated %.2f for %s",
			amountBDT, victim.AllocatedAmountBDT, victimID)
	}

	victim.Paid = true
	victim.ReliefAmountBDT = amountBDT
	victim.PaymentReference = paymentReference
	victim.ReceiptHash = receiptHash

	victimBytes, err = json.Marshal(victim)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyVictim(victimID), victimBytes)
	if err != nil {
		return err
	}

	s.emit(ctx, "VictimPaymentRecorded", map[string]interface{}{
		"victimID": victimID, "amountBDT": amountBDT, "paymentReference": paymentReference,
		"receiptHash": receiptHash, "legacy": true,
	})
	return nil
}

// ReviewFlaggedVictim closes the ML-fraud loop: the fraud detector can mark
// a victim FLAGGED, but only an explicit admin review lets that victim enter
// the payment flow (ProposeVictimPayment refuses unreviewed FLAGGED victims).
// approve=true REQUIRES a review note (on-chain audit trail).
func (s *SmartContract) ReviewFlaggedVictim(ctx contractapi.TransactionContextInterface,
	victimID string, approve bool, note string) error {

	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can review flagged victims")
	}

	victimBytes, err := ctx.GetStub().GetState(keyVictim(victimID))
	if err != nil {
		return err
	}
	if victimBytes == nil {
		return fmt.Errorf("Victim %s not found", victimID)
	}

	var victim Victim
	if err := json.Unmarshal(victimBytes, &victim); err != nil {
		return err
	}
	if !strings.EqualFold(victim.FraudStatus, "FLAGGED") {
		return fmt.Errorf("Victim %s is not FLAGGED (status: %s)", victimID, victim.FraudStatus)
	}
	if approve && note == "" {
		return fmt.Errorf("A review note is required when approving a flagged victim")
	}

	victim.ReviewedByAdmin = approve
	victim.AdminReviewNote = note

	victimBytes, err = json.Marshal(victim)
	if err != nil {
		return err
	}
	if err := ctx.GetStub().PutState(keyVictim(victimID), victimBytes); err != nil {
		return err
	}

	s.emit(ctx, "FlaggedVictimReviewed", map[string]interface{}{
		"victimID": victimID, "approve": approve, "note": note,
	})
	return nil
}

// GetAllProposals returns EVERY payment proposal (PENDING, APPROVED,
// REJECTED, EXECUTED) for the full audit trail. GetPendingProposals only
// surfaces PENDING, so rejected/executed proposals were invisible to
// off-chain consumers even though the data lives on-chain.
func (s *SmartContract) GetAllProposals(ctx contractapi.TransactionContextInterface) (string, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("proposal:", "proposal;")
	if err != nil {
		return "", err
	}
	defer resultsIterator.Close()

	proposals := []PaymentProposal{}
	for resultsIterator.HasNext() {
		kv, err := resultsIterator.Next()
		if err != nil {
			return "", err
		}
		var proposal PaymentProposal
		if err := json.Unmarshal(kv.Value, &proposal); err != nil {
			return "", err
		}
		proposals = append(proposals, proposal)
	}

	bytes, err := json.Marshal(proposals)
	if err != nil {
		return "", err
	}
	return string(bytes), nil
}

// WithdrawReserve allows admin to withdraw from reserve pool with reason
func (s *SmartContract) WithdrawReserve(ctx contractapi.TransactionContextInterface,
	regionID string, amountBDT float64, reason string) error {

	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can withdraw reserve")
	}

	if amountBDT <= 0 {
		return fmt.Errorf("Withdrawal amount must be > 0")
	}
	if reason == "" {
		return fmt.Errorf("Withdrawal reason required")
	}

	distRec, err := s.getDistribution(ctx, regionID)
	if err != nil {
		return err
	}
	if !distRec.Finalized {
		return fmt.Errorf("Distribution not finalized for region %s", regionID)
	}
	if distRec.ReservePoolBDT < amountBDT {
		return fmt.Errorf("Insufficient reserve (%.2f < %.2f)", distRec.ReservePoolBDT, amountBDT)
	}

	distRec.ReservePoolBDT -= amountBDT
	if err := s.saveDistribution(ctx, distRec); err != nil {
		return err
	}

	// Update region
	regionBytes, err := ctx.GetStub().GetState(keyRegion(regionID))
	if err != nil {
		return err
	}
	var region Region
	if err := json.Unmarshal(regionBytes, &region); err != nil {
		return err
	}
	region.ReservePoolBDT = distRec.ReservePoolBDT
	regionBytes, err = json.Marshal(region)
	if err != nil {
		return err
	}
	err = ctx.GetStub().PutState(keyRegion(regionID), regionBytes)
	if err != nil {
		return err
	}

	s.emit(ctx, "ReserveWithdrawn", map[string]interface{}{
		"regionID": regionID, "amountBDT": amountBDT, "reason": reason, "remainingReserve": distRec.ReservePoolBDT,
	})
	return nil
}

// UpdateTargetFund - backward compatibility (now region-based)
func (s *SmartContract) UpdateTargetFund(ctx contractapi.TransactionContextInterface, newTargetBDT float64) error {
	admin, err := s.isAdmin(ctx)
	if err != nil {
		return err
	}
	if !admin {
		return fmt.Errorf("Only admin can update target")
	}
	if newTargetBDT <= 0 {
		return fmt.Errorf("Target must be > 0")
	}

	cfg, err := s.getConfig(ctx)
	if err != nil {
		return err
	}
	if cfg.Distributed {
		return fmt.Errorf("Already distributed")
	}

	cfg.TargetFundBDT = newTargetBDT
	if err := s.saveConfig(ctx, cfg); err != nil {
		return err
	}

	s.emit(ctx, "TargetFundUpdated", map[string]interface{}{"targetFundBDT": newTargetBDT})
	return nil
}

// ============================================================
//  MAIN
// ============================================================

func main() {
	chaincode, err := contractapi.NewChaincode(new(SmartContract))
	if err != nil {
		fmt.Printf("Error creating BlockRelief chaincode: %v\n", err)
		return
	}
	if err := chaincode.Start(); err != nil {
		fmt.Printf("Error starting BlockRelief chaincode: %v\n", err)
	}
}
