// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"net/http"
	"strconv"
	"strings"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Every active signal constrains the shared origin. Check the boundary
// through the durable path, including the operator's local status view.
func TestOverlappingResponses(t *testing.T) {
	for _, mode := range []string{"minute", "balance", "reset only"} {
		t.Run(mode, func(t *testing.T) {
			p, now := setup(t)
			*now = now.Truncate(time.Second)
			start := *now
			issue := func() event { return event{ID: ID(), Provider: "zenodo", Op: "lookup"} }
			seen := func(limit, remaining string, duration time.Duration) {
				ev := issue()
				if f := p.reserve(ev, Defaults, now.UnixMilli()); f != nil {
					t.Fatal(f)
				}
				h := http.Header{}
				if limit != "" {
					h.Set("X-RateLimit-Limit", limit)
				}
				if remaining != "" {
					h.Set("X-RateLimit-Remaining", remaining)
				}
				h.Set("X-RateLimit-Reset", strconv.FormatInt(start.Add(duration).Unix(), 10))
				if e := p.finish(ev, 0, "complete", h, 200); e != nil {
					t.Fatal(e)
				}
			}
			seen("6", "3", 11*time.Second)
			*now = now.Add(10 * time.Second)
			switch mode {
			case "minute":
				seen("7", "", 90*time.Second)
			case "balance":
				seen("", "4", 90*time.Second)
			default:
				seen("", "", 90*time.Second)
			}
			p.Close()
			next, e := New(p.st, false, true)
			if e != nil {
				t.Fatal(e)
			}
			defer next.Close()
			*now = start.Add(12 * time.Second)
			next.now = func() time.Time { return *now }
			if _, f := next.Connect("owner", now.Unix()+180, "", nil); f != nil {
				t.Fatal(f)
			}
			snapshot := next.Status("owner")
			u := snapshot["usage"].(usage)
			if u.Feedback.Until != start.Add(90*time.Second).UnixMilli() || u.Feedback.PerMinute != 6 || snapshot["providerRemaining"] != 2 {
				t.Errorf("later reset or stricter constraint lost: %+v", u.Feedback)
			}
			if snapshot["blocked"].(Map)["lookup"] != "UPSTREAM_LIMIT" || snapshot["earliestMs"].(Map)["lookup"] != start.Add(20*time.Second).UnixMilli() {
				t.Error("early status")
			}
			if f := next.reserve(issue(), Defaults, now.UnixMilli()); f == nil || f.Code != "UPSTREAM_LIMIT" {
				t.Fatal("early start")
			}
			// The next two unreported sends exhaust the lower balance.
			for _, sec := range []time.Duration{20, 30} {
				*now = start.Add(sec * time.Second)
				ev := issue()
				if f := next.reserve(ev, Defaults, now.UnixMilli()); f != nil {
					t.Fatal(f)
				}
				if e := next.finish(ev, 0, "complete", nil, 200); e != nil {
					t.Fatal(e)
				}
			}
			reset := start.Add(90 * time.Second).UnixMilli()
			if f := next.reserve(issue(), Defaults, reset-1); f == nil || f.Code != "UPSTREAM_LIMIT" {
				t.Fatal("early replenishment")
			}
			if f := next.reserve(issue(), Defaults, reset); f != nil {
				t.Fatal(f)
			}
		})
	}
}

func TestServiceUnavailableDelay(t *testing.T) {
	p, now := setup(t)
	tries := 0
	p.wire = wireFunc(func(req *http.Request) (*http.Response, error) {
		tries++
		resp, e := (fixture{}).RoundTrip(req)
		resp.StatusCode = http.StatusServiceUnavailable
		resp.Header = make(http.Header)
		resp.Header.Add("Retry-After", "3")
		resp.Header.Add("Retry-After", "124")
		return resp, e
	})
	send := func() *Fault {
		_, _, f := p.send(context.Background(), p.current.generation, Action{Op: "test"}, nil)
		return f
	}
	if f := send(); f == nil {
		t.Fatal("accepted response")
	}
	*now = now.Add(124*time.Second - time.Millisecond)
	if f := send(); f == nil || f.Code != "COOLDOWN" || tries != 1 {
		t.Error("ignored provider pause")
	}
	*now = now.Add(time.Millisecond)
	if f := send(); f == nil || tries != 2 {
		t.Error("did not permit explicit retry")
	}
}

func TestTimingRanges(t *testing.T) {
	now := time.Date(2026, 12, 13, 0, 0, 0, 0, time.UTC).UnixMilli()
	for _, name := range []string{"Retry-After", "X-RateLimit-Reset"} {
		for _, value := range []string{"9999999999999", strings.Repeat("9", 600)} {
			h := http.Header{}
			h.Set(name, value)
			pause := cooldown(h, now, 0, 0)
			if pause < time.Date(9999, 12, 31, 0, 0, 0, 0, time.UTC).UnixMilli() || pause > MaxJSONInteger {
				t.Error("unsafe or shortened time", name, len(value), pause)
			}
		}
	}
	h := http.Header{}
	h.Set("Retry-After", "2")
	h.Add("X-RateLimit-Reset", "invalid")
	if cooldown(h, now, 1, 17) < now+120017 {
		t.Error("invalid reset ignored")
	}
	u := usage{Latest: now - 50*day, GlobalStart: now - 50*day, Feedback: feedback{PerMinute: 1<<31 - 1, Until: now + day}}
	if f := budget(Defaults, u, event{Provider: "zenodo", Op: "lookup"}, now); f != nil {
		t.Error("expired start constrained a new minute")
	}
}

func TestRollbackWhileWaitingForResponse(t *testing.T) {
	p, now := setup(t)
	ev := event{ID: ID(), Provider: "zenodo", Op: "lookup", Started: now.UnixMilli()}
	if f := p.reserve(ev, Defaults, ev.Started); f != nil {
		t.Fatal(f)
	}
	*now = now.Add(-2 * time.Hour)
	h := http.Header{}
	h.Set("Retry-After", "600")
	if err := p.finish(ev, 0, "COOLDOWN", h, 429); err != nil {
		t.Fatal(err)
	}
	u, err := count(p.st.DB, ev.Provider, "", ev.Started+599999)
	if err != nil || u.Cooldown < ev.Started+600000 {
		t.Fatal("lost 429 during rollback")
	}
}
