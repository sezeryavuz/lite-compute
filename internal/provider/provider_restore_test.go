// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"encoding/base64"
	"encoding/hex"
	"net/http"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"testing"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A provider can return a residual balance which outlives the blanket
// pause after restore. A snapshot taken before the signal has no record
// of that lower limit. Controls must forbid spending it twice.
func TestNewerProviderFeedbackSurvivesRestore(t *testing.T) {
	p, now := setup(t)
	d := t.TempDir()
	archive, controls, root := filepath.Join(d, "archive"), filepath.Join(d, "controls"), filepath.Join(d, "recovered")
	snapshot, err := p.st.Backup(archive, "test", nil)
	if err != nil {
		t.Fatal(err)
	}
	ev := event{ID: ID(), Op: "lookup", Provider: "zenodo"}
	if f := p.reserve(ev, Defaults, now.UnixMilli()); f != nil {
		t.Fatal(f)
	}
	h := http.Header{}
	reset := now.Unix() + 3*86400
	h.Set("X-RateLimit-Remaining", "2")
	h.Set("X-RateLimit-Reset", strconv.FormatInt(reset, 10))
	if err = p.finish(ev, 0, "complete", h, 200); err != nil {
		t.Fatal(err)
	}
	p.Close()
	guard, err := p.st.ExportControls(controls)
	if err != nil {
		t.Fatal(err)
	}
	if err = catalog.Restore(root, archive, snapshot, controls, guard); err != nil {
		t.Fatal(err)
	}
	st, err := catalog.Open(root, "", false)
	if err != nil {
		t.Fatal(err)
	}
	defer st.Close()
	next, err := New(st, false, true)
	if err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	issue := func(ms int64) *Fault {
		return next.reserve(event{ID: ID(), Op: "lookup", Provider: "zenodo"}, Defaults, ms)
	}
	if f := issue(reset*1000 - 1); f == nil || f.Code != "COOLDOWN" {
		t.Fatal("lost post-backup provider restriction")
	}
	if f := issue(reset * 1000); f != nil {
		t.Fatal(f)
	}
}

// An older copy has one known start. Later controls carry a debit but
// no separate start. Restoring them must never release later bytes early.
func TestPayloadControlsAndRestore(t *testing.T) {
	p, now := setup(t)
	dir := t.TempDir()
	archive := filepath.Join(dir, "archive")
	controls := filepath.Join(dir, "controls")
	root := filepath.Join(dir, "recovered")
	// Keep these boundaries after the mandatory wall-clock restore pause.
	*now = now.Add(time.Hour)
	debit := func(n int64, state string) (int64, int64) {
		t.Helper()
		start := now.UnixMilli()
		ev := event{ID: ID(), Op: "file", Provider: "zenodo", Started: start, Bytes: 64 * MiB}
		if f := p.reserve(ev, Defaults, start); f != nil {
			t.Fatal(f)
		}
		*now = now.Add(17 * time.Second)
		if err := p.finish(ev, n, state, nil, 200); err != nil {
			t.Fatal(err)
		}
		return start, now.UnixMilli()
	}
	first, startOfBytes := debit(64*MiB, "complete")
	canary := []byte(ID() + ID())
	status, f := p.Connect("owner", now.Unix()+600, "", canary)
	if f != nil {
		t.Fatal(f)
	}
	handle := status["handle"].(string)
	// Simulate stale external material without reading or writing any
	// system credential store. The test alone retains these copies.
	prior := p.current
	prior.sealed = slices.Clone(prior.sealed)
	priorKey := slices.Clone(p.wrappingKey)
	defer clear(priorKey)
	defer clear(prior.sealed)
	snapshot, err := p.st.Backup(archive, "test", nil)
	if err != nil {
		t.Fatal(err)
	}
	p.Disconnect("owner")
	*now = now.Add(3 * time.Second)
	_, last := debit(13, "TRANSFER")
	p.Close()
	guard, err := p.st.ExportControls(controls)
	if err != nil {
		t.Fatal(err)
	}
	for _, file := range []string{controls, filepath.Join(archive, "catalog.sqlite"), filepath.Join(archive, "index.json")} {
		data, err := os.ReadFile(file)
		if err != nil {
			t.Fatal("recovery output unavailable")
		}
		for _, value := range [][]byte{canary, []byte(handle), prior.sealed, priorKey, []byte(prior.generation), []byte(p.libraryEpoch)} {
			if len(value) == 0 || bytes.Contains(data, value) || bytes.Contains(data, []byte(hex.EncodeToString(value))) ||
				bytes.Contains(data, []byte(base64.StdEncoding.EncodeToString(value))) || bytes.Contains(data, []byte(base64.RawURLEncoding.EncodeToString(value))) {
				t.Fatal("credential or binding in recovery output")
			}
		}
	}
	if err := catalog.Restore(root, archive, snapshot, controls, guard); err != nil {
		t.Fatal(err)
	}
	st, err := catalog.Open(root, "", false)
	if err != nil {
		t.Fatal(err)
	}
	defer st.Close()
	next, err := New(st, false, true)
	if err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	next.now = p.now
	if next.credentialed() || next.libraryEpoch == p.libraryEpoch || next.current.id != "" || next.Status("owner")["persistence"] != false {
		t.Fatal("restored a connection or storage authority")
	}
	if _, f := next.Connect("owner", now.Unix()+600, handle, canary); f == nil || next.credentialed() {
		t.Fatal("stale rotation after restore")
	}
	// A restored library cannot authenticate an earlier envelope even
	// if a stale backend offers the entire previous record and its key.
	stale := Manager{profile: next.profile, simulated: true, libraryEpoch: next.libraryEpoch, current: prior, wrappingKey: priorKey}
	dest, f := endpoint(Action{Op: "test"}, Defaults)
	if f != nil {
		t.Fatal("missing route")
	}
	req, err := http.NewRequest(http.MethodGet, dest.String(), nil)
	if err != nil || stale.authorizeTest(req) || req.Header.Get("Authorization") != "" {
		t.Fatal("restored stale binding")
	}
	release := last + 600000 + day
	for _, tc := range []struct {
		when           int64
		attempts       int
		amount, expiry int64
	}{
		{last, 2, 64*MiB + 13, startOfBytes + day},
		{first + day, 1, 64*MiB + 13, startOfBytes + day},
		{startOfBytes + day - 1, 1, 64*MiB + 13, startOfBytes + day},
		{startOfBytes + day, 1, 13, release},
		{last + day, 0, 13, release},
		{release - 1, 0, 13, release},
		{release, 0, 0, 0},
	} {
		*now = time.UnixMilli(tc.when)
		view := next.Status("owner")
		u := view["usage"].(usage)
		if view["connected"] != false || view["reason"] != "DISCONNECTED" || u.Metadata != 0 || u.Files != tc.attempts || u.Bytes != tc.amount || u.ByteNext != tc.expiry {
			t.Fatalf("inconsistent recovered allowance at %d: %+v", tc.when, u)
		}
	}
	reduced := Defaults
	reduced.Bytes = 13
	for _, ev := range []event{
		{ID: ID(), Op: "file", Provider: "zenodo", Bytes: 1},
		{ID: ID(), Op: "lookup", Provider: "zenodo", PreflightBytes: 1},
	} {
		if f := next.reserve(ev, reduced, last-1); f == nil || f.Code != "CLOCK" {
			t.Fatal("rollback", f)
		}
		if f := next.reserve(ev, reduced, release-1); f == nil || f.Code != "BYTE_LIMIT" {
			t.Fatal("premature byte release", f)
		}
	}
	if f := next.reserve(event{ID: ID(), Op: "file", Provider: "zenodo", Bytes: 13}, reduced, release); f != nil {
		t.Fatal("capacity failed to return after the full window", f)
	}
}

func TestInvalidProviderWindowBlocksUseAndRecovery(t *testing.T) {
	p, now := setup(t)
	dir := t.TempDir()
	for i, data := range []string{
		`null`, `{}`,
		`{"known":true,"remaining":0,"perMinute":1}`,
		`{"known":null,"remaining":0,"perMinute":1,"untilMs":3000000000000}`,
		`{"known":false,"remaining":9,"perMinute":3,"untilMs":3000000000000}`,
		`{"known":true,"remaining":-1,"perMinute":5,"untilMs":3000000000000}`,
		`{"known":true,"remaining":4,"perMinute":2147483648,"untilMs":3000000000000}`,
		`{"known":true,"remaining":1,"perMinute":6,"untilMs":-1}`,
		`{"known":true,"remaining":1,"perMinute":5,"untilMs":3000000000000,"untilMs":1}`,
	} {
		if _, err := p.st.DB.Exec("INSERT OR REPLACE INTO settings VALUES ('feedback:zenodo',?)", []byte(data)); err != nil {
			t.Fatal(err)
		}
		if f := p.reserve(event{ID: ID(), Provider: "zenodo", Op: "test"}, Defaults, now.UnixMilli()); f == nil || f.Code != "LEDGER" {
			t.Fatalf("invalid window %d opened a request", i)
		}
		name := filepath.Join(dir, strconv.Itoa(i))
		if _, err := p.st.ExportControls(name); err == nil {
			t.Fatalf("exported invalid control %d", i)
		}
		if _, err := os.Stat(name); !os.IsNotExist(err) {
			t.Fatalf("incomplete control %d left behind", i)
		}
	}
}
