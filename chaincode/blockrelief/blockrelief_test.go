package main

import (
	"encoding/json"
	"testing"

	"github.com/hyperledger/fabric-chaincode-go/pkg/cid"
	"github.com/hyperledger/fabric-chaincode-go/shimtest"
	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

type fixtureIdentity struct {
	cid.ClientIdentity
	org string
}

func (id fixtureIdentity) GetID() (string, error)    { return "CN=Fixture,OU=admin", nil }
func (id fixtureIdentity) GetMSPID() (string, error) { return id.org, nil }

func fixture(t *testing.T) (*contractapi.TransactionContext, *shimtest.MockStub) {
	t.Helper()
	stub := shimtest.NewMockStub("relief", nil)
	ctx := new(contractapi.TransactionContext)
	ctx.SetStub(stub)
	ctx.SetClientIdentity(fixtureIdentity{org: "Org1MSP"})
	return ctx, stub
}

func start(stub *shimtest.MockStub, id string, seconds int64) {
	stub.MockTransactionStart(id)
	stub.TxTimestamp.Seconds = seconds
	stub.TxTimestamp.Nanos = 0
}

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func TestDonationEndorsement(t *testing.T) {
	var first string
	for i := 0; i < 2; i++ {
		ctx, stub := fixture(t)
		cc := new(SmartContract)
		start(stub, "init", 1704067200)
		must(t, cc.InitializeRegion(ctx, "R1", "Test district", 1000))
		stub.MockTransactionEnd("init")
		start(stub, "gift", 1704067201)
		must(t, cc.DonateWithReference(ctx, "demo", "R1", 250, 1))
		stub.MockTransactionEnd("gift")
		record := stub.State[keyDonation("demo")]
		var d Donation
		must(t, json.Unmarshal(record, &d))
		if d.DonatedAt != "2024-01-01T00:00:01Z" || d.AmountBDT != 250 || d.RegionID != "R1" {
			t.Fatalf("unexpected donation: %+v", d)
		}
		if i > 0 && first != string(record) {
			t.Fatal("different ledger bytes for the same proposal")
		}
		first = string(record)
		start(stub, "retry", 1704067202)
		if cc.DonateWithReference(ctx, "demo", "R1", 50, 1) == nil {
			t.Fatal("duplicate reference accepted")
		}
		progress, err := cc.GetFundProgress(ctx)
		must(t, err)
		var report struct{ Donated, Target, Percent float64 }
		must(t, json.Unmarshal([]byte(progress), &report))
		if report.Donated != 250 || report.Target != 1000 || report.Percent != 25 {
			t.Fatalf("unexpected totals: %+v", report)
		}
		stub.MockTransactionEnd("retry")
	}
}

func TestInvalidTimeStopsDonation(t *testing.T) {
	ctx, stub := fixture(t)
	start(stub, "invalid", 1704067200)
	stub.TxTimestamp.Nanos = 1000000000
	if new(SmartContract).Donate(ctx, 50) == nil || stub.State[keyDonation("invalid")] != nil {
		t.Fatal("invalid timestamp must fail before a donation is written")
	}
	stub.MockTransactionEnd("invalid")
}

func TestProposalAndExecutionTimes(t *testing.T) {
	ctx, stub := fixture(t)
	cc := new(SmartContract)
	start(stub, "setup", 1704067200)
	victim, err := json.Marshal(Victim{VictimID: "V1", RegionID: "R1", AllocatedAmountBDT: 100})
	must(t, err)
	must(t, stub.PutState(keyVictim("V1"), victim))
	must(t, cc.saveDistribution(ctx, DistributionRecord{RegionID: "R1", Finalized: true}))
	stub.MockTransactionEnd("setup")

	start(stub, "proposal", 1704067201)
	must(t, cc.ProposeVictimPayment(ctx, "V1", 100))
	stub.MockTransactionEnd("proposal")
	const id = "PAY-V1-1704067201"
	start(stub, "first", 1704067202)
	must(t, cc.ApprovePayment(ctx, id))
	stub.MockTransactionEnd("first")
	start(stub, "early", 1704067203)
	if cc.ExecutePayment(ctx, id, "demo") == nil {
		t.Fatal("one approval should not authorize execution")
	}
	stub.MockTransactionEnd("early")
	ctx.SetClientIdentity(fixtureIdentity{org: "Org2MSP"})
	start(stub, "second", 1704067204)
	must(t, cc.ApprovePayment(ctx, id))
	stub.MockTransactionEnd("second")
	ctx.SetClientIdentity(fixtureIdentity{org: "Org1MSP"})
	start(stub, "execute", 1704067205)
	must(t, cc.ExecutePayment(ctx, id, "demo"))
	stub.MockTransactionEnd("execute")
	var p PaymentProposal
	must(t, json.Unmarshal(stub.State[keyProposal(id)], &p))
	if p.Status != "EXECUTED" || p.ProposedAt != "2024-01-01T00:00:01Z" || p.ExecutedAt != "2024-01-01T00:00:05Z" {
		t.Fatalf("unexpected proposal: %+v", p)
	}
}
