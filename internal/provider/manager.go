// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"io"
	"net/http"
	"os"
	"slices"
	"strings"
	"sync"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type Action struct {
	Op       string `json:"operation"`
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
	key        []byte
	generation string
	ctx        context.Context
	cancel     context.CancelFunc
}
type intent struct {
	action     Action
	generation string
	expires    time.Time
}
type Manager struct {
	st                  *catalog.Store
	mu                  sync.Mutex
	now                 func() time.Time
	wire                http.RoundTripper
	simulated           bool
	enabled             bool
	current             session
	previews            map[string]intent
	searches            map[string]string
	operator, requested Allowance
	last                string
	lastAt              int64
}

func New(st *catalog.Store, enable, simulate bool) (*Manager, error) {
	p := &Manager{st: st, now: time.Now, enabled: enable || simulate, simulated: simulate, operator: Defaults, requested: Defaults, previews: map[string]intent{}, searches: map[string]string{}}
	p.operator.Cache = st.Limits.CacheMiB
	if simulate {
		p.wire = fixture{}
	} else if enable {
		p.wire = transport()
	}
	var b []byte
	if e := st.DB.QueryRow("SELECT value FROM settings WHERE key='providerPreferences'").Scan(&b); e == nil {
		if Decode(b, &p.requested) != nil || !p.requested.valid() {
			return nil, catalog.ErrStorage
		}
	}
	_, e := st.DB.Exec("UPDATE ledger SET state='uncertain' WHERE state='pending'")
	return p, e
}
func (p *Manager) expire() {
	if p.current.id != "" && p.current.expiry <= p.now().Unix() {
		p.clear()
	}
}
func (p *Manager) clear() {
	if p.current.cancel != nil {
		p.current.cancel()
	}
	clear(p.current.key)
	p.current = session{}
	clear(p.previews)
	clear(p.searches)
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
	if !p.enabled || expires <= p.now().Unix() || p.current.id != "" && p.current.id != id ||
		p.current.handle != handle || len(key) > 0 && (!p.simulated || len(key) < 16 || len(key) > 512) ||
		len(key) == 0 && handle != "" {
		return nil, Fail("PROFILE", "Check owner, handle, session and supported access class.")
	}
	p.clear()
	p.current = session{id: id, expiry: expires, generation: ID()}
	p.current.ctx, p.current.cancel = context.WithCancel(context.Background())
	if len(key) != 0 {
		p.current.key = slices.Clone(key)
		p.current.handle = ID()
	}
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
func (p *Manager) revision() string { return Digest([]any{p.requested, p.current.generation}) }
func (p *Manager) Allowance(id, tag string, limits Allowance, reset bool) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if tag != p.revision() || !limits.valid() || p.current.id != "" && p.current.id != id {
		return false
	}
	if reset {
		limits = Defaults
	}
	if _, e := p.st.DB.Exec("INSERT INTO settings VALUES('providerPreferences',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", Canon(limits)); e != nil {
		return false
	}
	p.requested = limits
	clear(p.previews)
	if reset {
		p.clear()
	}
	return true
}
func (p *Manager) Status(id string) Map {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	effective := p.operator.min(p.requested)
	now := p.now()
	used, e := count(p.st.DB, "zenodo", "", now.UnixMilli())
	connected := p.current.id == id && id != ""
	reason := ""
	switch {
	case e != nil:
		reason = "LEDGER"
	case !p.enabled:
		reason = "OPERATOR_OFFLINE"
	case !p.simulated && now.After(reviewUntil):
		reason = "REVIEW_EXPIRED"
	case !connected:
		reason = "DISCONNECTED"
	case used.Cooldown > now.UnixMilli():
		reason = "COOLDOWN"
	case used.Latest > now.UnixMilli():
		reason = "CLOCK"
	case effective.Metadata <= used.Metadata:
		reason = "METADATA_LIMIT"
	}
	data := Map{"provider": "zenodo", "simulated": p.simulated, "allowed": p.enabled, "connected": connected,
		"profile": "anonymous-read@1", "reviewed": "2026-12-13", "reviewUntil": reviewUntil.Format(time.DateOnly), "reason": reason,
		"requested": p.requested, "operator": p.operator, "effective": effective, "usage": used,
		"localRemaining":    Map{"metadata": max(0, effective.Metadata-used.Metadata), "files": max(0, effective.Transfers-used.Files), "bytes": max(0, effective.Bytes-used.Bytes)},
		"providerRemaining": "unknown", "currency": "USD", "payable": 0, "persistence": false, "cache": "off",
		"lastCode": p.last, "lastAt": p.lastAt, "revision": p.revision(), "windows": Map{"globalMinute": 48, "globalHour": 1600, "searchMinute": 24, "searchPaceMs": 2500, "globalPaceMs": 1250}}
	if connected {
		data["handle"] = p.current.handle
		data["expires"] = p.current.expiry
		data["credential"] = len(p.current.key) > 0
	}
	return data
}
func (p *Manager) Preview(id string, a Action) (Map, *Fault) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	if p.current.id != id || id == "" {
		return nil, Fail("DISCONNECTED", "Enable the connection for this session first.")
	}
	l := p.requested.min(p.operator)
	if a.Op == "search" && a.Page == 1 && a.Search != "" {
		return nil, Fail("SEARCH", "Begin with a new search.")
	}
	destination, err := endpoint(a, l)
	if err != nil {
		return nil, err
	}
	if !p.simulated && p.now().After(reviewUntil) {
		return nil, Fail("REVIEW_EXPIRED", "Review current access terms.")
	}
	if a.Op == "search" && a.Page > 1 && p.searches[a.Search] != Sum([]byte(a.Term)) {
		return nil, Fail("SEARCH", "Supply the original query and search ID.")
	}
	if a.Search != "" && p.searches[a.Search] == "" {
		return nil, Fail("SEARCH", "Restart this search.")
	}
	now := p.now()
	for key, val := range p.previews {
		if !val.expires.After(now) {
			delete(p.previews, key)
		}
	}
	if len(p.previews) >= 32 {
		return nil, Fail("CAPACITY", "Allow unused confirmations to expire.")
	}
	token := ID()
	p.previews[token] = intent{a, p.current.generation, now.Add(2 * time.Minute)}
	auth := "anonymous"
	if len(p.current.key) > 0 {
		auth = "synthetic session token"
	}
	remote := "zenodo.org"
	if p.simulated {
		remote = "local fixture"
	}
	return Map{"confirmation": token, "action": a, "destination": remote, "path": destination.RequestURI(), "access": auth,
		"metadataAttempts": 1, "fileTransfers": map[bool]int{true: 1, false: 0}[a.Op == "file"], "deadlineSeconds": p.st.Limits.Deadline, "expires": now.Add(2 * time.Minute).Unix()}, nil
}

func (p *Manager) Do(ctx context.Context, id, token string, a Action) (Map, *catalog.Object, *Fault) {
	p.mu.Lock()
	p.expire()
	i, ok := p.previews[token]
	delete(p.previews, token)
	if !ok || !i.expires.After(p.now()) || p.current.id != id || p.current.generation != i.generation || Digest(a) != Digest(i.action) {
		p.mu.Unlock()
		return nil, nil, Fail("CONFIRMATION", "Review the exact operation again.")
	}
	if a.Op == "search" && a.Page == 1 {
		if len(p.searches) >= 100 {
			p.mu.Unlock()
			return nil, nil, Fail("CAPACITY", "Too many open searches.")
		}
		a.Search = ID()
		p.searches[a.Search] = Sum([]byte(a.Term))
	}
	deadline := time.Duration(p.st.Limits.Deadline) * time.Second
	ctx, cancel := context.WithTimeout(ctx, min(deadline, time.Until(time.Unix(p.current.expiry, 0))))
	stop := context.AfterFunc(p.current.ctx, cancel)
	p.mu.Unlock()
	defer stop()
	defer cancel()
	if a.Op == "file" {
		d, e := catalog.Data(p.st.DB, a.Dataset)
		if e != nil || !d.Rights.Fetch || d.Rights.Version != a.DOI || d.Rights.Source != "Zenodo" || !d.Rights.Process || !d.Rights.Retain {
			return nil, nil, Fail("RIGHTS", "Confirm processing rights and the pinned source version.")
		}
		release, e := p.st.Reserve(a.File.Size+65536, a.File.Size)
		if e != nil {
			return nil, nil, Fail("DISK_RESERVE", "Check saved and staging capacity.")
		}
		defer release()
		guard := Action{Op: "lookup", Record: a.Record, Search: a.Search}
		metadata, _, f := p.send(ctx, i.generation, guard)
		if f != nil {
			return nil, nil, f
		}
		rec, ok := metadata["record"].(Record)
		if !ok || rec.Digest != a.Metadata || rec.DOI != a.DOI || !slices.Contains(rec.Files, *a.File) {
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
	return p.send(ctx, i.generation, a)
}
func (p *Manager) pace() int64 {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.requested.min(p.operator).Pace
}

func (p *Manager) send(ctx context.Context, generation string, a Action) (out Map, obj *catalog.Object, fault *Fault) {
	p.mu.Lock()
	p.expire()
	now := p.now()
	l := p.requested.min(p.operator)
	if ctx.Err() != nil || p.current.generation != generation || generation == "" || p.wire == nil || !p.simulated && now.After(reviewUntil) {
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
	req.Header.Set("User-Agent", "LiteCompute/0 (https://github.com/sezeryavuz/lite-compute)")
	if len(p.current.key) > 0 {
		if !p.simulated {
			p.mu.Unlock()
			return nil, nil, Fail("PROFILE", "Keyless source.")
		}
		req.Header.Set("Authorization", "Bearer "+string(p.current.key))
	}
	ev := event{ID: ID(), Provider: "zenodo", Op: a.Op, Search: a.Search}
	if a.Op == "file" {
		ev.Bytes = a.File.Size
	}
	if f := p.reserve(ev, l, now.UnixMilli()); f != nil {
		p.mu.Unlock()
		return nil, nil, f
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
		p.last = state
		p.lastAt = p.now().Unix()
		if p.finish(ev, size, state, header, status) != nil {
			out = nil
			obj = nil
			fault = Fail("LEDGER", "Reconcile usage before retrying.")
		}
	}()
	resp, err := p.wire.RoundTrip(req)
	req.Header.Del("Authorization")
	if err != nil {
		return nil, nil, Fail("UNAVAILABLE", "The provider did not return a usable response.")
	}
	defer resp.Body.Close()
	header = resp.Header
	status = resp.StatusCode
	if status == 429 {
		return nil, nil, Fail("COOLDOWN", "The provider paused requests.")
	}
	if status != 200 || resp.Uncompressed || len(resp.TransferEncoding) > 0 && a.Op == "file" || header.Get("Content-Encoding") != "" && !strings.EqualFold(header.Get("Content-Encoding"), "identity") {
		return nil, nil, Fail("RESPONSE", "Unexpected status or encoding. No redirect was followed.")
	}
	if a.Op == "file" {
		if resp.ContentLength != ev.Bytes {
			return nil, nil, Fail("LENGTH", "The provider changed the declared file size.")
		}
		o, n, f := receive(p.st, resp.Body, *a.File)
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
