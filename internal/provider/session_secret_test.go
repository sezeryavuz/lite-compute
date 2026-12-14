// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"context"
	"net/http"
	"slices"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func erased(data []byte) bool {
	return len(data) > 0 && bytes.Equal(data, make([]byte, len(data)))
}

func TestInMemoryGrantRotation(t *testing.T) {
	p, now := setup(t)
	canary := []byte(ID() + ID())
	nonces := map[[12]byte]bool{}
	keys := map[string]bool{}
	seenHandles := map[string]bool{}
	for i := 0; i < 256; i++ {
		oldRecord, oldKey, oldHandle := p.current.sealed, p.wrappingKey, p.current.handle
		grant, f := p.Connect("owner", now.Unix()+120, oldHandle, canary)
		if f != nil || grant["configured"] != true || len(grant) != 2 {
			t.Fatal("grant")
		}
		if i > 0 && (!erased(oldRecord) || !erased(oldKey) || p.Remove("owner", oldHandle)) {
			t.Fatal("retired material or handle")
		}
		record, key := p.current.sealed, p.wrappingKey
		if len(record) != len(canary)+28 || len(key) != 32 || bytes.Contains(record, canary) || bytes.Contains(Canon(grant), canary) {
			t.Fatal("record and reply")
		}
		nonce := [12]byte(record[:12])
		if nonces[nonce] || keys[Sum(key)] || seenHandles[p.current.handle] {
			t.Fatal("rotation reused a nonce, key or handle")
		}
		nonces[nonce], keys[Sum(key)], seenHandles[p.current.handle] = true, true, true
	}
	previous := p.current.handle
	for _, candidate := range [][]byte{canary[:15], bytes.Repeat([]byte{'!'}, 513), append(slices.Clone(canary), '\r'), append(slices.Clone(canary), '\n'), append(slices.Clone(canary), 0), append(slices.Clone(canary), ' ')} {
		if _, f := p.Connect("owner", now.Unix()+60, previous, candidate); f == nil || f.Code != "PROFILE" || p.current.handle != previous {
			t.Fatal("invalid token replaced active grant")
		}
	}
	epoch := p.libraryEpoch
	p.libraryEpoch = ""
	if _, f := p.Connect("owner", now.Unix()+60, previous, canary); f == nil || p.current.handle != previous {
		t.Fatal("rotation without a library binding")
	}
	p.libraryEpoch = epoch
	if p.Delegation("owner") != "" {
		t.Fatal("delegated credential")
	}
	a := Action{Op: "test"}
	view, f := p.Preview("owner", a)
	if f != nil || bytes.Contains(Canon(view), canary) {
		t.Fatal("preview")
	}
	var sent *http.Request
	p.wire = wireFunc(func(req *http.Request) (*http.Response, error) {
		if req.Header.Get("Authorization") != "Bearer "+string(canary) || sent != nil {
			t.Fatal("unexpected test authorization")
		}
		sent = req
		return fixture{}.RoundTrip(req)
	})
	if _, _, f = p.Do(context.Background(), "owner", view["confirmation"].(string), a); f != nil || sent == nil || sent.Header.Get("Authorization") != "" {
		t.Fatal("one confirmed send and header cleanup")
	}
	usage, err := count(p.st.DB, "zenodo", "", now.UnixMilli())
	if err != nil || usage.Metadata != 1 {
		t.Fatal("confirmation charged incorrectly")
	}
	record, key := p.current.sealed, p.wrappingKey
	p.Disconnect("owner")
	if !erased(record) || !erased(key) || p.credentialed() {
		t.Fatal("material retained after disconnect")
	}
}

func TestOnlyBoundSessionCanOpen(t *testing.T) {
	p, now := setup(t)
	other, _ := setup(t)
	value := []byte(ID() + ID())
	if _, f := p.Connect("owner", now.Unix()+120, "", value); f != nil {
		t.Fatal("credential setup")
	}
	req := func() *http.Request {
		u, f := endpoint(Action{Op: "test"}, Defaults)
		if f != nil {
			t.Fatal("fixture test route")
		}
		r, err := http.NewRequest("GET", u.String(), nil)
		if err != nil {
			t.Fatal("request")
		}
		return r
	}
	// Even supplying both earlier halves in a fresh process context does
	// not restore the grant. These copies never leave test memory.
	old := p.current
	other.current.id, other.current.handle, other.current.generation, other.current.expiry = old.id, old.handle, old.generation, old.expiry
	other.current.sealed = slices.Clone(old.sealed)
	other.wrappingKey = slices.Clone(p.wrappingKey)
	r := req()
	if p.libraryEpoch == other.libraryEpoch || other.authorizeTest(r) || r.Header.Get("Authorization") != "" {
		t.Fatal("reused grant across libraries")
	}
	for _, change := range []func(*Manager, *http.Request){
		func(p *Manager, _ *http.Request) { p.current.id = ID() },
		func(p *Manager, _ *http.Request) { p.current.handle = ID() },
		func(p *Manager, _ *http.Request) { p.current.generation = ID() },
		func(p *Manager, _ *http.Request) { p.current.expiry++ },
		func(p *Manager, _ *http.Request) { p.profile.Provider = "other" },
		func(p *Manager, _ *http.Request) { p.profile.Version = "other" },
		func(p *Manager, _ *http.Request) { p.profile.Account = "other" },
		func(p *Manager, _ *http.Request) { p.profile.Tier = "other" },
		func(p *Manager, _ *http.Request) { p.simulated = false },
		func(_ *Manager, r *http.Request) { r.Method = "POST" },
		func(_ *Manager, r *http.Request) { r.URL.Host = "fixture.invalid" },
		func(_ *Manager, r *http.Request) { r.URL.Path = "/api/records" },
	} {
		m := &Manager{current: old, profile: p.profile, libraryEpoch: p.libraryEpoch, wrappingKey: p.wrappingKey, simulated: true}
		r := req()
		change(m, r)
		if m.authorizeTest(r) || r.Header.Get("Authorization") != "" {
			t.Fatal("accepted changed binding")
		}
	}
}

func TestCorruptSessionRefusesBeforeSending(t *testing.T) {
	p, now := setup(t)
	calls := 0
	p.wire = wireFunc(func(req *http.Request) (*http.Response, error) {
		calls++
		return fixture{}.RoundTrip(req)
	})
	for _, damage := range []func(*Manager){
		func(m *Manager) { m.current.sealed[0] ^= 1 },
		func(m *Manager) { m.current.sealed[12] ^= 1 },
		func(m *Manager) { m.current.sealed[len(m.current.sealed)-1] ^= 1 },
		func(m *Manager) { m.current.sealed = m.current.sealed[:10] },
		func(m *Manager) { m.wrappingKey[0] ^= 1 },
		func(m *Manager) { m.wrappingKey = nil },
		func(m *Manager) { m.current.sealed = nil },
		func(m *Manager) { m.libraryEpoch = ID() },
	} {
		if _, f := p.Connect("owner", now.Unix()+180, "", []byte(ID()+ID())); f != nil {
			t.Fatal("configuration")
		}
		a := Action{Op: "test"}
		preview, f := p.Preview("owner", a)
		if f != nil {
			t.Fatal("preview")
		}
		damage(p)
		if p.Delegation("owner") != "" {
			t.Fatal("anonymous fallback")
		}
		if _, _, f = p.Do(context.Background(), "owner", preview["confirmation"].(string), a); f == nil || f.Code != "PROFILE" || calls != 0 {
			t.Fatal("dispatch accepted a damaged binding")
		}
		if p.credentialed() || p.current.id != "" {
			t.Fatal("did not revoke invalid session")
		}
		used, err := count(p.st.DB, "zenodo", "", now.UnixMilli())
		if err != nil || used.Metadata != 0 || used.PendingFiles != 0 {
			t.Fatal("charged unsent request")
		}
	}
}
