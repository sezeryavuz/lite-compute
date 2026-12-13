// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"net/http"
	"strconv"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Advance the provider clock by three seconds only once the reservation
// becomes visible. A second operation must wait from the actual dispatch,
// even when the service is replaced between the two operations.
func TestDelayedDispatchSpacing(t *testing.T) {
	p, now := setup(t)
	current := time.UnixMilli(now.UnixMilli())
	delayed := false
	p.now = func() time.Time {
		if !delayed {
			var pending int
			if e := p.st.DB.QueryRow("SELECT count(*) FROM ledger WHERE state='pending'").Scan(&pending); e != nil {
				t.Fatal(e)
			}
			if pending > 0 {
				delayed = true
				current = current.Add(3 * time.Second)
			}
		}
		return current
	}
	var dispatched time.Time
	p.wire = wireFunc(func(req *http.Request) (*http.Response, error) {
		dispatched = current
		return (fixture{}).RoundTrip(req)
	})
	a := Action{Op: "search", Term: "synthetic", Size: 1, Page: 1}
	if _, _, f := p.send(context.Background(), p.current.generation, a, nil); f != nil {
		t.Fatal(f)
	}
	if !delayed || dispatched.IsZero() {
		t.Fatal("no delayed dispatch")
	}
	p.Close()
	next, e := New(p.st, false, true)
	if e != nil {
		t.Fatal(e)
	}
	defer next.Close()
	send := func(op string, after int64) *Fault {
		return next.reserve(event{ID: ID(), Provider: "zenodo", Op: op}, next.effective(), dispatched.UnixMilli()+after)
	}
	if f := send("test", 1249); f == nil || f.Code != "PACING" {
		t.Fatalf("global pace after delayed writer: %v", f)
	}
	if f := send("search", 2499); f == nil || f.Code != "SEARCH_RATE" {
		t.Fatalf("search pace after delayed writer: %v", f)
	}
	if f := send("search", 2500); f != nil {
		t.Fatal(f)
	}
}

func TestMoreRestrictiveFeedback(t *testing.T) {
	p, now := setup(t)
	ms := now.UnixMilli()
	ev := event{ID: ID(), Provider: "zenodo", Op: "test"}
	if f := p.reserve(ev, Defaults, ms); f != nil {
		t.Fatal(f)
	}
	h := http.Header{}
	h.Add("X-RateLimit-Limit", "60")
	h.Add("X-RateLimit-Limit", "5")
	h.Add("X-RateLimit-Remaining", "59")
	h.Add("X-RateLimit-Remaining", "0")
	h.Add("X-RateLimit-Reset", strconv.FormatInt(now.Unix()+10, 10))
	h.Add("X-RateLimit-Reset", strconv.FormatInt(now.Unix()+120, 10))
	if e := p.finish(ev, 0, "complete", h, 200); e != nil {
		t.Fatal(e)
	}
	u, e := count(p.st.DB, "zenodo", "", ms)
	if e != nil || !u.Feedback.Known || u.Feedback.Remaining != 0 || u.Feedback.PerMinute != 5 || u.Feedback.Until < (now.Unix()+120)*1000 {
		t.Fatal("a stricter provider header was ignored")
	}
	h.Add("Retry-After", "1")
	h.Add("Retry-After", now.Add(300*time.Second).UTC().Format(http.TimeFormat))
	if cooldown(h, ms, 1, 0) < (now.Unix()+300)*1000 {
		t.Fatal("shortened provider pause")
	}
	for _, invalid := range []string{"+3", "-0", "3.0", "1, 2", ""} {
		single := http.Header{}
		single.Set("Retry-After", invalid)
		if cooldown(single, ms, 1, 5) < ms+120005 {
			t.Fatal("malformed delay")
		}
	}
}

func TestFileRequiresPreflightWindow(t *testing.T) {
	p, now := setup(t)
	p.operator.Metadata = 1
	a := Action{Op: "test"}
	if _, _, f := p.send(context.Background(), p.current.generation, a, nil); f != nil {
		t.Fatal(f)
	}
	*now = now.Add(2 * time.Second)
	status := p.Status("owner")
	next := status["earliestMs"].(Map)
	if status["blocked"].(Map)["file"] != "PREFLIGHT_LIMIT" || next["file"] != next["lookup"] {
		t.Fatal("file review must include the pre-transfer metadata window")
	}
}

func TestAbandonedTransferRequiresFullRecoveryWindow(t *testing.T) {
	p, now := setup(t)
	before := time.Now().UnixMilli()
	if _, e := p.st.DB.Exec("INSERT INTO ledger VALUES(?, 'zenodo', 'file','',?,?,'pending')", ID(), now.Add(-25*time.Hour).UnixMilli(), 128*MiB); e != nil {
		t.Fatal(e)
	}
	restarted, e := New(p.st, false, true)
	if e != nil {
		t.Fatal(e)
	}
	defer restarted.Close()
	u, e := count(p.st.DB, "zenodo", "", time.Now().UnixMilli())
	if e != nil || u.Files != 1 || u.Bytes != 128*MiB || u.Pending != 0 || u.ByteNext < before+day {
		t.Fatal("lost uncertain transfer")
	}
	if f := budget(Defaults, u, event{Provider: "zenodo", Op: "file", Bytes: 1}, u.Latest+2000); f == nil || f.Code != "BYTE_LIMIT" {
		t.Fatal(f)
	}
}
