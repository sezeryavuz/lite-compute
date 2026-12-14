// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"context"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestEligibility(t *testing.T) {
	r := zenodoPolicy()
	now := time.Date(2026, 12, 14, 0, 0, 0, 0, time.UTC)
	if r.authorize("lookup", now) != nil || r.authorize("upload", now) == nil {
		t.Fatal("verb")
	}
	for _, mutate := range []func(*profile){
		func(p *profile) { p.Price = "charged" }, func(p *profile) { p.Price = "" },
		func(p *profile) { p.Tier = "upgraded" }, func(p *profile) { p.Account = "unknown" },
		func(p *profile) { p.Verb = "POST" }, func(p *profile) { p.Provider = "unreviewed" },
		func(p *profile) { p.Evidence = nil }, func(p *profile) { p.Expires = "2026-12-14" },
		func(p *profile) { p.Origin = "https://example.invalid" },
	} {
		a := r
		mutate(&a)
		if a.authorize("lookup", now) == nil {
			t.Fatal("unreviewed access")
		}
	}
	p, n := setup(t)
	test := Action{Op: "test"}
	v, _ := p.Preview("owner", test)
	p.profile.Price = "unknown"
	if _, _, err := p.Do(context.Background(), "owner", v["confirmation"].(string), test); err == nil || err.Code != "FREE_POLICY" {
		t.Fatal(err)
	}
	if p.Status("owner")["usage"].(usage).Metadata != 0 {
		t.Fatal("charged for preview")
	}
	p.profile = r
	*n = n.Add(2 * time.Hour)
	p.operator.Metadata = 1
	limits := Defaults
	limits.Metadata = 60
	limits.Cache = 16
	if p.SetAllowance("owner", p.revision(), limits, false) != nil {
		t.Fatal("preferences")
	}
	u := p.Status("owner")
	if a := u["effective"].(Allowance); a.Metadata != 1 || a.Cache != 0 || a.CacheHours != 0 || a.Pace < 1250 {
		t.Fatal(a)
	}
	if u["providerRemaining"] != "unknown" || u["payable"] != 0 || u["persistence"] != false {
		t.Fatal("offline status")
	}
}
func TestCeilingFile(t *testing.T) {
	path := filepath.Join(t.TempDir(), "guard.json")
	for _, b := range []string{`{}`, `null`, `{"key":"secret"}`, `{"pageSize":null}`, `{"metadataAttempts24h":-1}`, `{"concurrent":1,"concurrent":2}`} {
		if os.WriteFile(path, []byte(b), 0600) != nil {
			t.Fatal("file")
		}
		if _, f := OperatorLimits(path); f == nil {
			t.Error("invalid ceiling accepted")
		}
	}
	if os.WriteFile(path, []byte(`{"paceMs":3600,"transfers24h":200,"metadataAttempts24h":8}`), 0600) != nil {
		t.Fatal("file")
	}
	l, f := OperatorLimits(path)
	if f != nil || l.Pace != 3600 || l.Page != 10 || l.Transfers != 2 || l.Metadata != 8 {
		t.Fatal(l, f)
	}
}
func TestUpstreamFeedback(t *testing.T) {
	p, now := setup(t)
	seen := func(ev event, remaining, cap string) {
		if f := p.reserve(ev, Defaults, now.UnixMilli()); f != nil {
			t.Fatal(f)
		}
		h := http.Header{}
		h.Set("X-RateLimit-Limit", cap)
		h.Set("X-RateLimit-Remaining", remaining)
		h.Set("X-RateLimit-Reset", strconv.FormatInt(now.Unix()+90, 10))
		if e := p.finish(ev, 0, "complete", h, 200); e != nil {
			t.Fatal(e)
		}
	}
	issue := func() event { return event{ID: ID(), Provider: "zenodo", Op: "lookup"} }
	seen(issue(), "1", "4")
	*now = now.Add(2 * time.Second)
	if f := p.reserve(issue(), Defaults, now.UnixMilli()); f == nil || f.Code != "UPSTREAM_LIMIT" {
		t.Fatal(f)
	}
	*now = now.Add(15 * time.Second)
	held := issue()
	if f := p.reserve(held, Defaults, now.UnixMilli()); f != nil {
		t.Fatal(f)
	}
	if p.unreserve(held, now.UnixMilli()) != nil {
		t.Fatal("unsent refund")
	}
	seen(issue(), "15", "48")
	*now = now.Add(25 * time.Second)
	restarted, e := New(p.st, false, true)
	if e != nil {
		t.Fatal(e)
	}
	defer restarted.Close()
	if f := restarted.reserve(issue(), Defaults, now.UnixMilli()); f == nil || f.Code != "UPSTREAM_LIMIT" {
		t.Fatal(f)
	}
	*now = now.Add(120 * time.Second)
	seen(issue(), "invalid", "5")
	*now = now.Add(30 * time.Second)
	if f := p.reserve(issue(), Defaults, now.UnixMilli()); f == nil || f.Code != "UPSTREAM_LIMIT" {
		t.Fatal(f)
	}
}
func TestSimulatedScopeAndExpiry(t *testing.T) {
	p, now := setup(t)
	second, _ := setup(t)
	secret := []byte(ID() + ID())
	grant, f := p.Connect("owner", now.Unix()+5, "", secret)
	if f != nil {
		t.Fatal(f)
	}
	handle := grant["handle"].(string)
	if _, f := second.Connect("owner", now.Unix()+2, handle, secret); f == nil {
		t.Fatal("cross-library substitution")
	}
	if _, f := p.Preview("owner", Action{Op: "search", Page: 1, Size: 1, Term: "public"}); f == nil || f.Code != "PROFILE" {
		t.Fatal("keyless operation")
	}
	preview, _ := p.Preview("owner", Action{Op: "test"})
	if _, _, f := second.Do(context.Background(), "owner", preview["confirmation"].(string), Action{Op: "test"}); f == nil {
		t.Fatal("cross-library confirmation")
	}
	old := p.current.sealed
	*now = now.Add(6 * time.Second)
	if p.Status("owner")["connected"] != false || !bytes.Equal(old, make([]byte, len(old))) {
		t.Fatal("expiry")
	}
	if _, _, f := p.Do(context.Background(), "owner", preview["confirmation"].(string), Action{Op: "test"}); f == nil {
		t.Fatal("expired grant")
	}
}
func TestFinalDispatch(t *testing.T) {
	p, now := setup(t)
	p.operator.Metadata = 1
	var performed atomic.Int32
	p.wire = wireFunc(func(r *http.Request) (*http.Response, error) {
		performed.Add(1)
		return (fixture{}).RoundTrip(r)
	})
	var wg sync.WaitGroup
	for i := range 20 {
		action := Action{Op: "test"}
		if i%2 == 0 {
			action = Action{Op: "search", Page: 1, Size: 10, Term: "synthetic"}
		}
		v, f := p.Preview("owner", action)
		if f != nil {
			t.Fatal(f)
		}
		wg.Go(func() { p.Do(context.Background(), "owner", v["confirmation"].(string), action) })
	}
	wg.Wait()
	u, e := count(p.st.DB, "zenodo", "", now.UnixMilli())
	if e != nil || u.Metadata != 1 || u.Pending != 0 || performed.Load() != 1 {
		t.Fatal(u, e, performed.Load())
	}
}

type blockedBody struct {
	ctx          context.Context
	sent, closed bool
}

func (b *blockedBody) Close() error { b.closed = true; return nil }
func (b *blockedBody) Read(buf []byte) (int, error) {
	if !b.sent {
		if err := b.ctx.Err(); err != nil {
			return 0, err
		}
		b.sent = true
		return copy(buf, "a,b"), nil
	}
	<-b.ctx.Done()
	return 0, b.ctx.Err()
}

// A slow catalogue write can outlast a request before it reaches the
// transport. Use a real deadline on the test clock. Advance it at each
// boundary separately so host I/O speed cannot choose the case.
func TestPartialAndDeadline(t *testing.T) {
	for _, phase := range []string{"before dispatch", "after three bytes"} {
		t.Run(phase, func(t *testing.T) {
			synctest.Test(t, func(t *testing.T) {
				transferDeadline(t, phase == "before dispatch")
			})
		})
	}
}

func transferDeadline(t *testing.T, before bool) {
	t.Helper()
	p, now := setup(t)
	a := Action{Op: "file", Record: "1", Dataset: ID(), File: &File{Key: "a.csv", Size: int64(len(sample)), Checksum: "sha256:" + Sum([]byte(sample))}, Metadata: Sum(nil), DOI: ExampleDOI}
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()
	if _, _, f := p.send(ctx, p.current.generation, a, nil); f == nil || f.Code != "DISK_RESERVE" {
		t.Fatal("missing reservation")
	}
	hold, e := p.st.ReserveUpload(a.File.Size)
	if e != nil {
		t.Fatal(e)
	}
	defer hold.Release()

	var body *blockedBody
	calls := 0
	p.wire = wireFunc(func(r *http.Request) (*http.Response, error) {
		calls++
		body = &blockedBody{ctx: r.Context()}
		return &http.Response{StatusCode: 200, ContentLength: a.File.Size, Body: body}, nil
	})
	var observed error
	delayed := false
	if before {
		p.now = func() time.Time {
			if !delayed && observed == nil {
				var pending int
				observed = p.st.DB.QueryRow("SELECT count(*) FROM ledger WHERE state='pending'").Scan(&pending)
				if pending == 1 {
					delayed = true
					time.Sleep(125 * time.Millisecond)
				}
			}
			return *now
		}
	}
	out, obj, f := p.send(ctx, p.current.generation, a, hold)
	if observed != nil || delayed != before || ctx.Err() != context.DeadlineExceeded || f == nil || f.Code != "INTERRUPTED" || obj != nil || out != nil {
		t.Fatalf("delayed=%t, observation=%v, deadline=%v, failure=%v", delayed, observed, ctx.Err(), f)
	}
	readUsage := func() usage {
		u, err := count(p.st.DB, "zenodo", "", now.UnixMilli())
		if err != nil {
			t.Fatal(err)
		}
		return u
	}
	u := readUsage()
	if u.Metadata != 0 || u.Pending != 0 || u.Reserved != 0 || p.st.Space().Staging != 0 {
		t.Fatal("failed transfer left metadata or storage charges", u)
	}
	if before {
		if calls != 0 || u != (usage{}) {
			t.Fatal("undispatched transfer affected ledger", calls, u)
		}
	} else if calls != 1 || !body.sent || !body.closed || u.Bytes != 3 || u.Files != 1 {
		t.Fatal("partial response not charged exactly once", calls, u)
	}

	*now = now.Add(2 * time.Second)
	stopped, stop := context.WithCancel(context.Background())
	stop()
	p.wire = wireFunc(func(r *http.Request) (*http.Response, error) { t.Fatal("cancelled dispatch"); return nil, io.EOF })
	_, _, f = p.send(stopped, p.current.generation, a, hold)
	if f == nil || f.Code != "DISCONNECTED" || readUsage() != u {
		t.Fatal("cancelled request affected ledger", f)
	}
	if strings.Contains(string(Canon(p.Status("owner"))), a.Dataset) {
		t.Fatal("identifier leak")
	}
}

// Upper requests may exceed the effective ceiling. They must still be
// exactly representable in canonical JSON and round-trip across restart.
func TestPreferenceNumbers(t *testing.T) {
	p, _ := setup(t)
	original := p.revision()
	for i := range 8 {
		a := Defaults
		v := 1 << 53
		items := []*int{&a.Concurrent, &a.Page, &a.Attempts, &a.Metadata, &a.Transfers, &a.Cache, &a.CacheHours}
		if i == 7 {
			a.Bytes = int64(v)
		} else {
			*items[i] = v
		}
		if a.valid() {
			t.Errorf("unsafe request field %d", i)
		}
	}
	a := Defaults
	a.Bytes = 1<<63 - 1
	if p.SetAllowance("owner", original, a, false) == nil {
		t.Fatal("stored a value which cannot be reopened")
	}
	if p.revision() != original {
		t.Fatal("invalid change applied")
	}
}
