package main

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"sort"
	"strings"
	"sync"
	"time"

	"github.com/hyperledger/fabric-chaincode-go/pkg/cid"
	"github.com/hyperledger/fabric-chaincode-go/shimtest"
	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

// No wallet keys or peer credentials are loaded by this application.
type actor struct {
	cid.ClientIdentity
	role string
}

func (a actor) GetID() (string, error) {
	if a.role == "Admin" {
		return "CN=Sandbox,OU=admin", nil
	}
	return "CN=Sandbox-" + a.role, nil
}
func (a actor) GetMSPID() (string, error) {
	switch a.role {
	case "NGO":
		return "Org2MSP", nil
	case "Bank":
		return "Org3MSP", nil
	}
	return "Org1MSP", nil
}

type site struct {
	ID, Name             string
	Lat, Lon, Goal, Seed float64
}

var sites = []site{
	{"SYLHET", "Sylhet", 24.895, 91.87, 300000, 295000},
	{"KURIGRAM", "Kurigram", 25.81, 89.65, 250000, 165000},
	{"SUNAMGANJ", "Sunamganj", 25.065, 91.4, 200000, 116000},
	{"NETROKONA", "Netrokona", 24.88, 90.73, 150000, 63000},
	{"FENI", "Feni", 23.01, 91.4, 100000, 100000},
}

type campaign struct {
	site
	Raised, Reserve, Paid float64
	Count                 int
	Final                 bool
}
type report struct{ ID, Region, Status, Priority string }
type entry struct {
	ID, Time, Role, Org, Action, Region, Ref string
	Amount                                   float64
	Details                                  json.RawMessage
}
type overview struct {
	Role      string
	Regions   []campaign
	Homes     []Victim
	Proposals []PaymentProposal
	Reports   []report
	Log       []entry
	Version   int
}
type room struct {
	sync.Mutex
	stub    *shimtest.MockStub
	cc      SmartContract
	expires time.Time
	role    string
	reports []report
	events  []entry
	version int
}
type request struct {
	Action, Role, Region, ID, Priority string
	Amount, Version                    int
}

var denied = errors.New("This demo role cannot perform that action")
var stale = errors.New("This view changed. Refresh before trying again")

func (r *room) inspect() overview {
	o := overview{Role: r.role, Reports: r.reports, Log: r.events, Version: r.version, Proposals: []PaymentProposal{}}
	for _, s := range sites {
		c := campaign{site: s}
		var reg Region
		json.Unmarshal(r.stub.State[keyRegion(s.ID)], &reg)
		c.Final = reg.Distributed
		c.Reserve = reg.ReservePoolBDT
		for k, b := range r.stub.State {
			switch {
			case strings.HasPrefix(k, "donation:"):
				var d Donation
				json.Unmarshal(b, &d)
				if d.RegionID == s.ID {
					c.Raised += d.AmountBDT
				}
			case strings.HasPrefix(k, "victim:"):
				var v Victim
				json.Unmarshal(b, &v)
				if v.RegionID == s.ID {
					c.Count++
					c.Paid += v.ReliefAmountBDT
					o.Homes = append(o.Homes, v)
				}
			case strings.HasPrefix(k, "proposal:"):
				var p PaymentProposal
				json.Unmarshal(b, &p)
				if p.RegionID == s.ID {
					o.Proposals = append(o.Proposals, p)
				}
			}
		}
		o.Regions = append(o.Regions, c)
	}
	sort.Slice(o.Homes, func(i, j int) bool { return o.Homes[i].VictimID < o.Homes[j].VictimID })
	sort.Slice(o.Proposals, func(i, j int) bool { return o.Proposals[i].ProposalID < o.Proposals[j].ProposalID })
	return o
}

// The stub applies writes immediately. Stage each command on a separate stub
// and publish only after all contract operations succeed.
func clone(original *shimtest.MockStub) *shimtest.MockStub {
	s := shimtest.NewMockStub("relief", nil)
	s.MockTransactionStart("snapshot")
	for k, v := range original.State {
		if err := s.PutState(k, v); err != nil {
			panic(err)
		}
	}
	s.MockTransactionEnd("snapshot")
	return s
}
func (r *room) tx(role, region, ref string, amount float64, invoke func(*contractapi.TransactionContext) error) error {
	id := fmt.Sprintf("SIM-%04d", len(r.events)+1)
	ctx := new(contractapi.TransactionContext)
	ctx.SetStub(r.stub)
	identity := actor{role: role}
	ctx.SetClientIdentity(identity)
	r.stub.MockTransactionStart(id)
	defer r.stub.MockTransactionEnd(id)
	if err := invoke(ctx); err != nil {
		return err
	}
	select {
	case e := <-r.stub.ChaincodeEventsChannel:
		org, _ := identity.GetMSPID()
		r.events = append(r.events, entry{id, r.stub.TxTimestamp.AsTime().UTC().Format(time.RFC3339), role, org, e.EventName, region, ref, amount, json.RawMessage(e.Payload)})
	default:
		return errors.New("Expected an event from the contract")
	}
	return nil
}
func (r *room) addHome(region, id string, score float64) error {
	return r.tx("Admin", region, id, 0, func(ctx *contractapi.TransactionContext) error {
		return r.cc.RegisterVictim(ctx, id, region, "fixture-"+id, "Household "+id, score, 1, "VALID")
	})
}
func (r *room) calculate(region string) error {
	return r.tx("Admin", region, region, 0, func(ctx *contractapi.TransactionContext) error { return r.cc.RecalculateRegionAllocations(ctx, region) })
}
func (r *room) donate(region string, amount float64) error {
	ref := fmt.Sprintf("GIFT-%04d", len(r.events)+1)
	return r.tx("Donor", region, ref, amount, func(ctx *contractapi.TransactionContext) error {
		return r.cc.DonateWithReference(ctx, ref, region, amount, 0)
	})
}
func (r *room) finalize(region string) error {
	return r.tx("Admin", region, region, 0, func(ctx *contractapi.TransactionContext) error { return r.cc.FinalizeRegionDistribution(ctx, region) })
}
func newRoom(role string) (*room, error) {
	r := &room{role: role, stub: shimtest.NewMockStub("relief", nil), expires: time.Now().Add(time.Hour), reports: []report{}}
	for _, s := range sites {
		if err := r.tx("Admin", s.ID, s.ID, 0, func(ctx *contractapi.TransactionContext) error {
			return r.cc.InitializeRegion(ctx, s.ID, s.Name, s.Goal)
		}); err != nil {
			return nil, err
		}
		for j, score := range []float64{3, 2, 1} {
			if err := r.addHome(s.ID, fmt.Sprintf("%s-%02d", s.ID[:3], j+1), score); err != nil {
				return nil, err
			}
		}
		if err := r.calculate(s.ID); err != nil {
			return nil, err
		}
		if err := r.donate(s.ID, s.Seed); err != nil {
			return nil, err
		}
	}
	if err := r.finalize("FENI"); err != nil {
		return nil, err
	}
	r.role = "Admin"
	if err := r.apply(request{Action: "propose", Region: "FENI", ID: "FEN-01"}); err != nil {
		return nil, err
	}
	r.role = role
	return r, nil
}
func validRole(role string) bool {
	switch role {
	case "Admin", "Donor", "NGO", "Bank", "Volunteer":
		return true
	}
	return false
}
func (r *room) change(q request) error {
	if q.Version != r.version {
		return stale
	}
	if q.Action == "switch" && validRole(q.Role) {
		r.role = q.Role
		r.version++
		return nil
	}
	if len(r.events) >= 300 || len(r.reports) >= 50 && q.Action == "report" {
		return errors.New("Demo limit reached. Start a new session")
	}
	next := &room{stub: clone(r.stub), role: r.role, reports: append([]report{}, r.reports...), events: r.events}
	if err := next.apply(q); err != nil {
		return err
	}
	r.stub, r.events, r.reports = next.stub, next.events, next.reports
	r.version++
	return nil
}
func (r *room) apply(q request) error {
	state := r.inspect()
	var c campaign
	for _, s := range state.Regions {
		if s.ID == q.Region {
			c = s
			break
		}
	}
	if c.ID == "" {
		return errors.New("Select a campaign")
	}
	role := r.role
	if q.Action == "donate" && role == "Donor" {
		if q.Amount < 1 || float64(q.Amount) > c.Goal-c.Raised || c.Final {
			return errors.New("Choose a whole taka amount up to the remaining target")
		}
		return r.donate(c.ID, float64(q.Amount))
	}
	if q.Action == "report" && role == "Volunteer" {
		if c.Final || priority(q.Priority) == 0 {
			return errors.New("Choose an open region and a priority")
		}
		id := fmt.Sprintf("FIELD-%03d", len(r.reports)+1)
		r.reports = append(r.reports, report{id, c.ID, "Pending", q.Priority})
		return nil
	}
	if role == "Admin" {
		if q.Action == "finalize" {
			for _, p := range r.reports {
				if p.Region == c.ID && p.Status == "Pending" {
					return errors.New("Review pending field reports first")
				}
			}
			return r.finalize(c.ID)
		}
		if q.Action == "accept" || q.Action == "dismiss" {
			for i, p := range r.reports {
				if p.ID != q.ID || p.Region != c.ID || p.Status != "Pending" || c.Final {
					continue
				}
				if q.Action == "dismiss" {
					r.reports[i].Status = "Dismissed"
					return nil
				}
				if err := r.addHome(c.ID, p.ID, priority(p.Priority)); err != nil {
					return err
				}
				if err := r.calculate(c.ID); err != nil {
					return err
				}
				r.reports[i].Status = "Registered"
				return nil
			}
		}
		if q.Action == "propose" {
			for _, v := range state.Homes {
				if v.VictimID != q.ID || v.RegionID != c.ID || v.Paid {
					continue
				}
				for _, p := range state.Proposals {
					if p.VictimID == q.ID && p.Status != "REJECTED" {
						return errors.New("An active proposal already exists")
					}
				}
				return r.tx(role, c.ID, q.ID, v.AllocatedAmountBDT, func(ctx *contractapi.TransactionContext) error {
					return r.cc.ProposeVictimPayment(ctx, v.VictimID, v.AllocatedAmountBDT)
				})
			}
		}
	}
	for _, p := range state.Proposals {
		if p.ProposalID != q.ID || p.RegionID != c.ID {
			continue
		}
		return r.tx(role, c.ID, q.ID, p.AmountBDT, func(ctx *contractapi.TransactionContext) error {
			if role == "NGO" || role == "Bank" {
				if q.Action == "approve" {
					return r.cc.ApprovePayment(ctx, q.ID)
				}
				if q.Action == "reject" {
					return r.cc.RejectPayment(ctx, q.ID, "Demo review declined")
				}
			}
			if role == "Admin" && q.Action == "execute" {
				receipt := fmt.Sprintf("%x", sha256.Sum256([]byte(q.ID)))
				return r.cc.ExecutePayment(ctx, q.ID, receipt)
			}
			return denied
		})
	}
	return denied
}
func priority(p string) float64 {
	return map[string]float64{"Standard": 1, "Elevated": 2, "Urgent": 3}[p]
}

type service struct {
	sync.Mutex
	rooms map[string]*room
}

func (s *service) api(w http.ResponseWriter, req *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Content-Type", "application/json")
	fail := func(status int, msg string) {
		w.WriteHeader(status)
		json.NewEncoder(w).Encode(map[string]string{"error": msg})
	}
	var q request
	if req.Method == "POST" {
		if req.Header.Get("Content-Type") != "application/json" {
			fail(415, "Expected JSON")
			return
		}
		dec := json.NewDecoder(http.MaxBytesReader(w, req.Body, 2048))
		dec.DisallowUnknownFields()
		if dec.Decode(&q) != nil || dec.Decode(&struct{}{}) != io.EOF {
			fail(400, "Invalid input")
			return
		}
	} else if req.Method != "GET" {
		fail(405, "Method not allowed")
		return
	}
	key := req.Header.Get("X-Demo-Session")
	s.Lock()
	for k, r := range s.rooms {
		if time.Now().After(r.expires) {
			delete(s.rooms, k)
		}
	}
	if q.Action == "start" && validRole(q.Role) {
		if len(s.rooms) >= 150 {
			s.Unlock()
			fail(429, "Demo is busy. Try later.")
			return
		}
		buf := make([]byte, 24)
		rand.Read(buf)
		key = hex.EncodeToString(buf)
		r, err := newRoom(q.Role)
		if err != nil {
			s.Unlock()
			log.Print(err)
			fail(500, "Unable to start demo")
			return
		}
		s.rooms[key] = r
	}
	r, ok := s.rooms[key]
	if q.Action == "end" {
		delete(s.rooms, key)
		s.Unlock()
		w.WriteHeader(204)
		return
	}
	s.Unlock()
	if !ok {
		fail(401, "Session expired. Choose a demo account to restart.")
		return
	}
	r.Lock()
	defer r.Unlock()
	if req.Method == "POST" && q.Action != "start" {
		if err := r.change(q); err != nil {
			code := 409
			if errors.Is(err, denied) {
				code = 403
			}
			fail(code, err.Error())
			return
		}
	}
	json.NewEncoder(w).Encode(struct {
		Key   string
		State overview
	}{key, r.inspect()})
}
func main() {
	s := &service{rooms: make(map[string]*room)}
	mux := http.NewServeMux()
	mux.HandleFunc("/api/session", s.api)
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "ok") })
	mux.Handle("/", http.FileServer(http.Dir("web")))
	port := os.Getenv("PORT")
	if port == "" {
		port = "10000"
	}
	server := http.Server{Addr: ":" + port, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second, WriteTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		mux.ServeHTTP(w, r)
	})}
	log.Fatal(server.ListenAndServe())
}
