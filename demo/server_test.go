package main

import (
	"reflect"
	"testing"
)

func seeded(t *testing.T, role string) *room {
	t.Helper()
	r, err := newRoom(role)
	if err != nil {
		t.Fatal(err)
	}
	return r
}
func step(t *testing.T, r *room, q request, success bool) {
	t.Helper()
	before := r.inspect()
	q.Version = r.version
	err := r.change(q)
	if (err == nil) != success {
		t.Fatalf("%s as %s: expected success=%v, got %v", q.Action, r.role, success, err)
	}
	if !success && !reflect.DeepEqual(before, r.inspect()) {
		t.Fatal("rejected action changed state")
	}
}
func TestVotesAndRelease(t *testing.T) {
	r := seeded(t, "Admin")
	id := r.inspect().Proposals[0].ProposalID
	vote := request{Action: "approve", ID: id, Region: "FENI"}
	pay := request{Action: "execute", ID: id, Region: "FENI"}
	step(t, r, vote, false)
	step(t, r, request{Action: "switch", Role: "NGO"}, true)
	step(t, r, vote, true)
	step(t, r, vote, false)
	step(t, r, request{Action: "switch", Role: "Admin"}, true)
	step(t, r, pay, false)
	step(t, r, request{Action: "switch", Role: "Bank"}, true)
	step(t, r, vote, true)
	step(t, r, pay, false)
	step(t, r, request{Action: "switch", Role: "Admin"}, true)
	step(t, r, pay, true)
	step(t, r, pay, false)
	if r.inspect().Proposals[0].Status != "EXECUTED" {
		t.Fatal("missing execution")
	}
}
func TestDonations(t *testing.T) {
	r, other := seeded(t, "Donor"), seeded(t, "Donor")
	for _, a := range []int{-1, 0, 5001} {
		step(t, r, request{Action: "donate", Region: "SYLHET", Amount: a}, false)
	}
	q := request{Action: "donate", Region: "SYLHET", Amount: 1000, Version: r.version}
	step(t, r, q, true)
	if r.change(q) != stale {
		t.Fatal("replay")
	}
	if other.inspect().Regions[0].Raised != 295000 || r.inspect().Regions[0].Raised != 296000 {
		t.Fatal("unexpected balance")
	}
}
func TestRegistration(t *testing.T) {
	r := seeded(t, "Volunteer")
	step(t, r, request{Action: "report", Region: "SYLHET", Priority: "Urgent"}, true)
	accept := request{Action: "accept", Region: "SYLHET", ID: "FIELD-001"}
	step(t, r, accept, false)
	step(t, r, request{Action: "switch", Role: "Donor"}, true)
	step(t, r, request{Action: "donate", Region: "SYLHET", Amount: 5000}, true)
	step(t, r, request{Action: "switch", Role: "Admin"}, true)
	closeRegion := request{Action: "finalize", Region: "SYLHET"}
	step(t, r, closeRegion, false)
	step(t, r, accept, true)
	step(t, r, accept, false)
	if len(r.inspect().Homes) != 16 {
		t.Fatal("registration")
	}
	step(t, r, closeRegion, true)
}
