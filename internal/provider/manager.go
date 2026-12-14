// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"database/sql"
	"io"
	"net/http"
	"os"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type progress struct{ bytes *atomic.Int64 }

func (p progress) Write(data []byte) (int, error) {
	p.bytes.Add(int64(len(data)))
	return len(data), nil
}

type Action struct {
	Op       string `json:"operation"`
	Contact  string `json:"contact,omitempty"`
	Identify bool   `json:"identify,omitzero"`
	Term     string `json:"term,omitempty"`
	Search   string `json:"searchId,omitempty"`
	Page     int    `json:"page,omitzero"`
	Size     int    `json:"size,omitzero"`
	Record   string `json:"recordId,omitempty"`
	File     *File  `json:"file,omitempty"`
	Metadata string `json:"metadataDigest,omitempty"`
	DOI      string `json:"versionDoi,omitempty"`
	Dataset  string `json:"dataset,omitempty"`
}
type session struct {
	id, handle string
	expiry     int64
	sealed     []byte
	generation string
	ctx        context.Context
	cancel     context.CancelFunc
}
type Manager struct {
	profile             profile
	st                  *catalog.Store
	mu                  sync.Mutex
	now                 func() time.Time
	wire                http.RoundTripper
	simulated           bool
	enabled             bool
	current             session
	libraryEpoch        string
	wrappingKey         []byte
	previews            map[string]intent
	searches            map[string]searchState
	records             map[recordKey]recordReview
	operator, requested Allowance
	last                string
	lastAt              int64
	received            atomic.Int64
	expected            int64
	fileGeneration      string
}

func New(st *catalog.Store, enable, simulate bool, ceilings ...Allowance) (*Manager, error) {
	p := &Manager{st: st, now: time.Now, enabled: enable || simulate, simulated: simulate, operator: Defaults, requested: Defaults, previews: map[string]intent{}, searches: map[string]searchState{}, records: map[recordKey]recordReview{}}
	if enable && simulate {
		return nil, catalog.ErrConflict
	}
	p.profile = zenodoPolicy()
	for _, a := range ceilings {
		if !a.valid() {
			return nil, catalog.ErrConflict
		}
		p.operator = p.operator.min(a)
	}
	p.operator.Cache = min(p.operator.Cache, st.Limits.CacheMiB)
	if simulate {
		p.libraryEpoch = ID()
		p.wire = fixture{}
	} else if enable {
		p.wire = transport()
	}
	var b []byte
	if e := st.DB.QueryRow("SELECT value FROM settings WHERE key='providerPreferences'").Scan(&b); e == nil {
		if Decode(b, &p.requested) != nil || !p.requested.valid() {
			return nil, catalog.ErrStorage
		}
	} else if e != sql.ErrNoRows {
		return nil, catalog.ErrStorage
	}
	// A pending dispatch may have happened after a slow reservation. Charge
	// the full reservation from recovery unless its recorded time is later.
	// Never repair a missing or impossible timestamp on startup. Keep the
	// damaged row visible to accounting so the provider remains blocked.
	_, e := st.DB.Exec("UPDATE ledger SET state='uncertain',time=max(time,?) WHERE state='pending' AND time BETWEEN 1 AND ?", p.now().UnixMilli(), LastProviderTime)
	return p, e
}

// Expire zeroes the session credential even when the owner stays idle.
// AcceptsCredential is constant for the installation. Only an isolated
// fixture transport can exercise credential entry in this build.
func (p *Manager) AcceptsCredential() bool { return p.simulated }

func (p *Manager) Expire() { p.mu.Lock(); defer p.mu.Unlock(); p.expire() }
func (p *Manager) expire() {
	if p.current.id != "" && p.current.expiry <= p.now().Unix() {
		p.clear()
	}
}
func (p *Manager) clear() {
	if p.current.cancel != nil {
		p.current.cancel()
	}
	clear(p.current.sealed)
	clear(p.wrappingKey)
	p.wrappingKey = nil
	p.current = session{}
	p.expected = 0
	p.received.Store(0)
	p.fileGeneration = ""
	clear(p.previews)
	clear(p.searches)
	clear(p.records)
	p.last = ""
	p.lastAt = 0
}
func (p *Manager) Disconnect(id string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.current.id == id {
		p.clear()
	}
}
func (p *Manager) Close() { p.mu.Lock(); defer p.mu.Unlock(); p.clear() }
func (p *Manager) Connect(id string, expires int64, handle string, key []byte) (Map, *Fault) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	if p.eligible("test", p.now()) != nil || id == "" || expires <= p.now().Unix() || p.current.id != "" && p.current.id != id ||
		p.current.handle != handle || len(key) > 0 && (!p.simulated || !validFixtureToken(key)) ||
		len(key) == 0 && handle != "" {
		return nil, Fail("PROFILE", "Check owner, handle, session and supported access class.")
	}
	if _, err := count(p.st.DB, "zenodo", "", p.now().UnixMilli()); err != nil {
		return nil, Fail("LEDGER", "Review provider accounting before connecting.")
	}
	next := session{id: id, expiry: expires, generation: ID()}
	var wrapping []byte
	if len(key) != 0 {
		next.handle = ID()
		next.sealed, wrapping = p.protect(next, key)
		if next.sealed == nil {
			return nil, Fail("PROFILE", "Unable to protect the simulated credential.")
		}
	}
	p.clear()
	p.current, p.wrappingKey = next, wrapping
	p.current.ctx, p.current.cancel = context.WithCancel(context.Background())
	return Map{"configured": true, "handle": p.current.handle}, nil
}
func (p *Manager) Remove(id, handle string) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.current.id != id || p.current.handle != handle {
		return false
	}
	p.clear()
	return true
}
func (p *Manager) revision() string {
	return Digest([]any{p.requested, p.operator, p.current.generation, p.profile.Version})
}
func (p *Manager) SetAllowance(id, tag string, limits Allowance, reset bool) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	if tag != p.revision() || p.current.id != "" && p.current.id != id {
		return catalog.ErrConflict
	}
	if !limits.valid() {
		return Fail("LIMITS", "Use nonnegative safe integers and a pacing interval no longer than a day.")
	}
	if reset {
		limits = Defaults
	}
	hold, e := p.st.ReserveUpload(65536)
	if e != nil {
		return e
	}
	defer hold.Release()
	if e := hold.Publish(func(tx *sql.Tx) error {
		_, err := tx.Exec("INSERT INTO settings VALUES('providerPreferences',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", Canon(limits))
		return err
	}); e != nil {
		return e
	}
	p.requested = limits
	clear(p.previews)
	if reset {
		p.clear()
	}
	return nil
}

func (p *Manager) Status(id string) Map {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	effective := p.effective()
	now := p.now()
	used, e := count(p.st.DB, "zenodo", "", now.UnixMilli())
	connected := p.current.id == id && id != ""
	reason := ""
	switch {
	case e != nil:
		reason = "LEDGER"
	case p.eligible("test", now) != nil:
		reason = p.eligible("test", now).Code
	case !connected:
		reason = "DISCONNECTED"
	case used.Cooldown > now.UnixMilli():
		reason = "COOLDOWN"
	case max(used.Latest, used.LastRecorded) > now.UnixMilli():
		reason = "CLOCK"
	case used.Feedback.Known && used.Feedback.Remaining == 0:
		reason = "UPSTREAM_LIMIT"
	case effective.Metadata <= used.Metadata:
		reason = "METADATA_LIMIT"
	}
	data := Map{"provider": "zenodo", "simulated": p.simulated, "allowed": p.eligible("test", now) == nil, "connected": connected,
		"registry": p.profile, "profile": p.profile.Version, "reviewed": p.profile.Reviewed, "reviewUntil": p.profile.Expires, "reason": reason,
		"requested": p.requested, "operator": p.operator, "effective": effective, "usage": used,
		"localRemaining":    Map{"metadata": max(0, effective.Metadata-used.Metadata), "files": max(0, effective.Transfers-used.Files), "bytes": max(0, effective.Bytes-used.Bytes)},
		"providerRemaining": "unknown", "currency": "USD", "payable": 0, "persistence": false, "cache": "off",
		"lastCode": p.last, "lastAt": p.lastAt, "revision": p.revision(), "windows": Map{"globalMinute": 48, "globalHour": 1600, "searchMinute": 24, "searchPaceMs": 2500, "globalPaceMs": 1250}}
	data["usageKnown"] = e == nil
	data["nowMs"] = now.UnixMilli()
	next, reasons := Map{}, Map{}
	data["earliestMs"] = next
	data["blocked"] = reasons
	if connected {
		data["handle"] = p.current.handle
		data["expires"] = p.current.expiry
		data["credential"] = p.credentialed()
	}
	if e != nil {
		// Do not present a failed or partial read as a fresh allowance.
		// Keep disconnect and deletion available to a connected owner.
		data["allowed"] = false
		data["usage"], data["localRemaining"], data["capacity"] = Map{}, Map{}, Map{}
		for _, op := range p.profile.Operations {
			reasons[op] = "LEDGER"
		}
		return data
	}
	data["capacity"] = dimensions(effective, p.requested, p.operator, used)
	for _, op := range p.profile.Operations {
		next[op] = used.eligibleTime(effective, op, now.UnixMilli())
		f := budget(effective, used, event{Op: op, Provider: "zenodo", Bytes: 1}, now.UnixMilli())
		switch {
		case reason != "" && !(op == "file" && reason == "METADATA_LIMIT"):
			reasons[op] = reason
		case f != nil:
			reasons[op] = f.Code
		case op == "file" && effective.Metadata <= used.Metadata:
			reasons[op] = "PREFLIGHT_LIMIT"
		case op == "search" && (effective.Page == 0 || effective.Attempts == 0):
			reasons[op] = "SEARCH_LIMIT"
		default:
			reasons[op] = ""
		}
	}
	if used.Feedback.Known {
		data["providerRemaining"] = used.Feedback.Remaining
	}
	if connected {
		if p.credentialed() {
			for _, op := range []string{"search", "lookup", "file"} {
				reasons[op] = "SYNTHETIC_TEST_ONLY"
			}
		}
		if p.fileGeneration == p.current.generation && p.expected > 0 {
			data["transfer"] = Map{"received": p.received.Load(), "expected": p.expected, "active": used.PendingFiles > 0}
		}
	}
	return data
}
func (p *Manager) Preview(id string, a Action) (Map, *Fault) {
	return p.Review(id, "", a)
}

func (p *Manager) Review(id, epoch string, a Action) (Map, *Fault) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	if !p.permits(id, epoch, a.Op) {
		return nil, Fail("DISCONNECTED", "Enable the connection for this session first.")
	}
	l := p.effective()
	if epoch != "" && (a.Contact != "" || a.Identify) {
		return nil, Fail("PROFILE", "Only the owner may choose a contact for a public search.")
	}
	destination, err := endpoint(a, l)
	if err != nil {
		return nil, err
	}
	if f := p.eligible(a.Op, p.now()); f != nil {
		return nil, f
	}
	if p.credentialed() && a.Op != "test" {
		return nil, Fail("PROFILE", "The synthetic credential can authorize only a simulated test. Disconnect before using keyless operations.")
	}
	search, f := p.link(id, a)
	if f != nil {
		return nil, f
	}
	now := p.now()
	used, e := count(p.st.DB, "zenodo", search, now.UnixMilli())
	if e != nil {
		return nil, Fail("LEDGER", "Accounting unavailable.")
	}
	if a.Op == "file" && (a.File.Size > p.st.Limits.Source || a.File.Size > l.Bytes-used.Bytes || l.Transfers <= used.Files) {
		return nil, Fail("FILE_BUDGET", "Check file size and transfer capacity before requesting a fresh record.")
	}
	for key, val := range p.previews {
		if !val.expires.After(now) {
			delete(p.previews, key)
		}
	}
	if len(p.previews) >= 32 {
		return nil, Fail("CAPACITY", "Allow unused confirmations to expire.")
	}
	token := ID()
	p.previews[token] = intent{id, p.current.generation, Digest(a), search, now.Add(2 * time.Minute)}
	auth := "anonymous"
	if p.credentialed() {
		auth = "synthetic session token"
	}
	remote := "zenodo.org"
	if p.simulated {
		remote = "local fixture"
	}
	disclosed := a
	disclosed.Contact = ""
	view := Map{"confirmation": token, "action": disclosed, "contactIncluded": a.Identify, "destination": remote, "path": destination.RequestURI(), "access": auth,
		"capacity": dimensions(l, p.requested, p.operator, used), "earliestMs": used.eligibleTime(l, a.Op, now.UnixMilli()), "metadataAttempts": 1, "fileTransfers": map[bool]int{true: 1, false: 0}[a.Op == "file"], "deadlineSeconds": p.st.Limits.Deadline, "expires": now.Add(2 * time.Minute).Unix()}
	if epoch != "" {
		delete(view, "capacity")
	}
	if search != "" {
		view["searchRemaining"] = max(0, l.Attempts-used.Attempts)
	}
	return view, nil
}

func (p *Manager) Do(ctx context.Context, id, token string, a Action) (Map, *catalog.Object, *Fault) {
	return p.Dispatch(ctx, id, "", token, a)
}

func (p *Manager) Dispatch(ctx context.Context, id, epoch, token string, a Action) (result Map, object *catalog.Object, failure *Fault) {
	p.mu.Lock()
	p.expire()
	i, ok := p.previews[token]
	if !ok || id != i.actor || !p.permits(id, epoch, a.Op) || p.current.generation != i.generation {
		p.mu.Unlock()
		return nil, nil, Fail("CONFIRMATION", "Review the exact operation again.")
	}
	delete(p.previews, token)
	search, f := p.link(id, a)
	if f != nil || search != i.search || !i.expires.After(p.now()) || Digest(a) != i.digest {
		p.mu.Unlock()
		return nil, nil, Fail("CONFIRMATION", "Review the exact operation again.")
	}
	a.Search = search
	if a.Op == "search" && a.Page == 1 {
		a.Search = ID()
	}
	deadline := time.Duration(p.st.Limits.Deadline) * time.Second
	ctx, cancel := context.WithTimeout(ctx, min(deadline, time.Unix(p.current.expiry, 0).Sub(p.now())))
	stop := context.AfterFunc(p.current.ctx, cancel)
	p.mu.Unlock()
	defer stop()
	defer cancel()
	// A successful record lookup can still be followed by a rights,
	// capacity or integrity refusal. Report the whole approved operation.
	defer func() {
		if failure == nil {
			return
		}
		p.mu.Lock()
		defer p.mu.Unlock()
		if p.current.generation == i.generation {
			p.last = failure.Code
			p.lastAt = p.now().Unix()
		}
	}()
	var hold *catalog.Reservation
	if a.Op == "file" {
		d, e := catalog.Data(p.st.DB, a.Dataset)
		if e != nil || !d.Rights.Fetch || d.Rights.Version != a.DOI || d.Rights.Source != "Zenodo" || !d.Rights.Process || !d.Rights.Retain {
			return nil, nil, Fail("RIGHTS", "Confirm processing rights and the pinned source version.")
		}
		hold, e = p.st.ReserveUpload(a.File.Size + 65536)
		if e != nil {
			return nil, nil, Fail("DISK_RESERVE", "Check saved and staging capacity.")
		}
		defer hold.Release()
		guard := Action{Op: "lookup", Record: a.Record, Search: a.Search}
		metadata, _, f := p.transmit(ctx, i.generation, guard, nil, a.File.Size)
		if f != nil {
			return nil, nil, f
		}
		rec, ok := metadata["record"].(Record)
		if !ok || rec.Digest != a.Metadata || rec.DOI != a.DOI || rec.License != d.Rights.License || !slices.Contains(rec.Files, *a.File) {
			return nil, nil, Fail("SOURCE_CHANGED", "Review the current version and file details again.")
		}
		select {
		case <-ctx.Done():
			return nil, nil, Fail("INTERRUPTED", "Reconfirm after interruption.")
		case <-time.After(time.Duration(max(1250, p.pace())) * time.Millisecond):
		}
		if _, e = catalog.Data(p.st.DB, a.Dataset); e != nil {
			return nil, nil, Fail("RIGHTS", "Source no longer accessible.")
		}
	}
	out, obj, problem := p.send(ctx, i.generation, a, hold)
	if problem == nil && (a.Op == "search" || a.Op == "lookup") {
		p.mu.Lock()
		defer p.mu.Unlock()
		p.expire()
		if p.current.generation != i.generation || ctx.Err() != nil {
			return nil, nil, Fail("INTERRUPTED", "Check current session and permissions.")
		}
		p.recordReview(id, a, out)
	}
	return out, obj, problem
}
func (p *Manager) pace() int64 {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.effective().Pace
}

func (p *Manager) send(ctx context.Context, generation string, a Action, hold *catalog.Reservation) (Map, *catalog.Object, *Fault) {
	return p.transmit(ctx, generation, a, hold, 0)
}

// A file may no longer fit by the time its preview is confirmed. Check
// the current file pools in the refresh transaction without debiting
// them. The later transfer reserves its own attempt and byte allowance.
func (p *Manager) transmit(ctx context.Context, generation string, a Action, hold *catalog.Reservation, preflightBytes int64) (out Map, obj *catalog.Object, fault *Fault) {
	if a.Op == "file" && (hold == nil || a.File == nil || !hold.Covers(a.File.Size)) {
		return nil, nil, Fail("DISK_RESERVE", "Check transfer capacity.")
	}
	p.mu.Lock()
	p.expire()
	now := p.now()
	l := p.effective()
	if f := p.eligible(a.Op, now); f != nil {
		p.mu.Unlock()
		return nil, nil, f
	}
	if ctx.Err() != nil || p.current.generation != generation || generation == "" || p.wire == nil {
		p.mu.Unlock()
		return nil, nil, Fail("DISCONNECTED", "Review identity, deadline and route eligibility.")
	}
	u, e := endpoint(a, l)
	if e != nil {
		p.mu.Unlock()
		return nil, nil, e
	}
	req, err := http.NewRequestWithContext(ctx, "GET", u.String(), nil)
	if err != nil {
		p.mu.Unlock()
		return nil, nil, Fail("ROUTE", "Unsupported provider request.")
	}
	req.Header.Set("Accept-Encoding", "identity")
	agent := "LiteCompute/1.0 (+https://github.com/sezeryavuz/lite-compute"
	if a.Identify {
		agent += "; " + a.Contact
	}
	req.Header.Set("User-Agent", agent+")")
	if p.credentialed() {
		if !p.simulated || a.Op != "test" {
			p.mu.Unlock()
			return nil, nil, Fail("PROFILE", "Keyless source.")
		}
	}
	ev := event{ID: ID(), Provider: "zenodo", Op: a.Op, Search: a.Search, PreflightBytes: preflightBytes}
	if a.Op == "file" {
		ev.Bytes = a.File.Size
	}
	if f := p.reserve(ev, l, now.UnixMilli()); f != nil {
		p.mu.Unlock()
		return nil, nil, f
	}
	// The ledger transaction may have waited for a writer. Revalidate at
	// the dispatch boundary. Before dispatch a cancellation costs nothing.
	check := p.now()
	if ctx.Err() != nil || check.Unix() >= p.current.expiry || p.eligible(a.Op, check) != nil || check.Before(now) {
		err := p.unreserve(ev, check.UnixMilli())
		p.mu.Unlock()
		if err != nil {
			return nil, nil, Fail("LEDGER", "Reconcile the unsent reservation.")
		}
		return nil, nil, Fail("INTERRUPTED", "No provider request was dispatched.")
	}
	if a.Op == "file" {
		p.fileGeneration = generation
		p.expected = ev.Bytes
		p.received.Store(0)
	}
	if p.credentialed() && !p.authorizeTest(req) {
		err := p.unreserve(ev, check.UnixMilli())
		p.clear()
		p.mu.Unlock()
		if err != nil {
			return nil, nil, Fail("LEDGER", "Reconcile the unsent reservation.")
		}
		return nil, nil, Fail("PROFILE", "The simulated credential could not be verified. Connect again.")
	}
	p.mu.Unlock()
	var header http.Header
	var size int64
	var status int
	defer func() {
		p.mu.Lock()
		defer p.mu.Unlock()
		p.expire()
		if p.current.generation != generation || ctx.Err() != nil {
			if obj != nil {
				os.Remove(p.st.Path(*obj))
			}
			obj = nil
			out = nil
			fault = Fail("INTERRUPTED", "Review the prior attempt before retrying.")
		}
		state := "complete"
		if fault != nil {
			state = fault.Code
		}
		if generation == p.current.generation {
			p.last = state
			p.lastAt = p.now().Unix()
		}
		if p.finish(ev, size, state, header, status) != nil {
			if obj != nil {
				os.Remove(p.st.Path(*obj))
			}
			out = nil
			obj = nil
			fault = Fail("LEDGER", "Reconcile usage before retrying.")
		}
	}()
	// A slow durable reservation must never let the next send start
	// early. While it is pending no peer can dispatch. Settle the
	// request windows at the transport boundary. A positive payload
	// has its own rolling window from final settlement.
	ev.Started = p.now().UnixMilli()
	defer req.Header.Del("Authorization")
	defer req.Header.Del("User-Agent")
	resp, err := p.wire.RoundTrip(req)
	if err != nil {
		return nil, nil, Fail("UNAVAILABLE", "The provider did not return a usable response.")
	}
	defer resp.Body.Close()
	header = resp.Header
	status = resp.StatusCode
	if status == 429 {
		return nil, nil, Fail("COOLDOWN", "The provider paused requests.")
	}
	if status != 200 || resp.Uncompressed || !compatibleMedia(header, a.File) || len(resp.TransferEncoding) > 0 && a.Op == "file" || header.Get("Content-Encoding") != "" && !strings.EqualFold(header.Get("Content-Encoding"), "identity") {
		return nil, nil, Fail("RESPONSE", "Unexpected status or encoding. No redirect was followed.")
	}
	if a.Op == "file" {
		if resp.ContentLength != ev.Bytes {
			return nil, nil, Fail("LENGTH", "The provider changed the declared file size.")
		}
		o, n, f := receive(p.st, hold, io.TeeReader(resp.Body, progress{&p.received}), *a.File)
		size = n
		if f != nil {
			return nil, nil, f
		}
		return Map{"recordId": a.Record, "versionDoi": a.DOI, "fileKey": a.File.Key, "checksum": a.File.Checksum, "metadataDigest": a.Metadata}, &o, nil
	}
	b, err := io.ReadAll(io.LimitReader(resp.Body, MiB+1))
	if err != nil || len(b) > MiB {
		return nil, nil, Fail("METADATA_SIZE", "Provider response too large or interrupted.")
	}
	if a.Op == "test" {
		return Map{"reachable": true, "credentialVerified": false}, nil, nil
	}
	data, f := project(b, a)
	return data, nil, f
}
