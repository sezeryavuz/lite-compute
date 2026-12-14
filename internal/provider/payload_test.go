// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"io"
	"net/http"
	"os"
	"strconv"
	"strings"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Measure both ends of a transfer independently. This fixture advances
// only its own clock. All bytes arrive after dispatch, including the
// bytes in an interrupted response.
func TestRollingPayloadWindow(t *testing.T) {
	for _, tc := range []struct{ name, payload string }{
		{"complete", sample}, {"partial", sample[:3]}, {"empty", ""},
	} {
		t.Run(tc.name, func(t *testing.T) {
			p, now := setup(t)
			began := now.UnixMilli()
			file := File{Key: "table.csv", Size: int64(len(sample)), Checksum: "sha256:" + Sum([]byte(sample))}
			a := Action{Op: "file", Record: "1", File: &file, DOI: ExampleDOI, Metadata: Sum([]byte("fixture")), Dataset: ID()}
			hold, err := p.st.ReserveUpload(file.Size)
			if err != nil {
				t.Fatal(err)
			}
			defer hold.Release()
			calls := 0
			p.wire = wireFunc(func(*http.Request) (*http.Response, error) {
				calls++
				*now = now.Add(17 * time.Second)
				return &http.Response{StatusCode: 200, Header: http.Header{}, ContentLength: file.Size, Body: io.NopCloser(strings.NewReader(tc.payload))}, nil
			})
			_, obj, f := p.send(context.Background(), p.current.generation, a, hold)
			if obj != nil {
				defer os.Remove(p.st.Path(*obj))
			}
			if calls != 1 || (obj != nil) != (tc.payload == sample) || (f == nil) != (tc.payload == sample) {
				t.Fatal("unexpected response", calls, f)
			}
			received := int64(len(tc.payload))
			end := now.UnixMilli()
			p.Close()
			restarted, err := New(p.st, false, true)
			if err != nil {
				t.Fatal(err)
			}
			defer restarted.Close()
			restarted.now = p.now
			for _, when := range []int64{end, began + day - 1, began + day, end + day - 1, end + day} {
				*now = time.UnixMilli(when)
				u, err := count(p.st.DB, "zenodo", "", when)
				if err != nil {
					t.Fatal(err)
				}
				if u.Pending != 0 || u.Reserved != 0 || (u.Files == 1) != (when < began+day) {
					t.Errorf("incorrect attempt or pending count at +%d ms: %d %d", when-began, u.Files, u.Pending)
				}
				want, release := received, end+day
				if when >= end+day || received == 0 {
					want, release = 0, 0
				}
				if u.Bytes != want || u.ByteNext != release {
					t.Errorf("at +%d ms got %d bytes, next +%d, want %d bytes and release %d", when-began, u.Bytes, u.ByteNext-began, want, release)
				}
				if when < began+day || received == 0 {
					continue
				}
				limits := Defaults
				limits.Bytes = received
				for _, op := range []event{
					{Op: "file", Provider: "other", Bytes: 1},
					{Op: "lookup", Provider: "zenodo", PreflightBytes: 1},
				} {
					f := budget(limits, u, op, when)
					if want > 0 && (f == nil || f.Code != "BYTE_LIMIT") || want == 0 && f != nil {
						t.Errorf("unexpected %s admission at +%d ms: %v", op.Op, when-began, f)
					}
				}
			}
		})
	}
}

// A legacy file entry has no separate end time. Its transfer must have
// completed within the longest deadline. Do not use a shorter current
// profile to infer the earlier ceiling.
func TestLegacyPayloadWindow(t *testing.T) {
	for name, limits := range Profiles {
		if limits.Deadline > 600 {
			t.Fatal("Review legacy payload retention before increasing deadline for", name)
		}
	}
	p, now := setup(t)
	start := now.UnixMilli()
	if _, err := p.st.DB.Exec("INSERT INTO ledger VALUES(?, 'zenodo','file','',?,9,'TRANSFER')", ID(), start); err != nil {
		t.Fatal(err)
	}
	for _, when := range []int64{start + day, start + day + 599999, start + day + 600000} {
		*now = time.UnixMilli(when)
		u, err := count(p.st.DB, "zenodo", "", when)
		if err != nil || u.Files != 0 || u.Metadata != 0 || u.Latest != start {
			t.Fatal(err, u)
		}
		if when == start+day+600000 {
			if u.Bytes != 0 || u.Next != 0 || u.ByteNext != 0 {
				t.Fatal("legacy charge failed to expire")
			}
		} else if u.Bytes != 9 || u.ByteNext != start+day+600000 || u.Next != u.ByteNext {
			t.Fatal("released an earlier file before the last possible byte")
		}
	}
}

func TestPayloadClockAndAtomicity(t *testing.T) {
	p, now := setup(t)
	start := now.UnixMilli()
	ev := event{ID: ID(), Provider: "zenodo", Op: "file", Bytes: 10, Started: start}
	if f := p.reserve(ev, Defaults, start); f != nil {
		t.Fatal(f)
	}
	*now = now.Add(20 * time.Second)
	if err := p.finish(ev, 11, "complete", nil, 200); err == nil {
		t.Fatal("over-reservation settlement accepted")
	}
	if _, err := p.st.DB.Exec("INSERT INTO settings VALUES(?,?)", "dispatch:"+ev.ID, []byte("conflict")); err != nil {
		t.Fatal(err)
	}
	if err := p.finish(ev, 7, "TRANSFER", nil, 200); err == nil {
		t.Fatal("timing record overwritten")
	}
	if _, err := p.st.DB.Exec("DELETE FROM settings WHERE key=?", "dispatch:"+ev.ID); err != nil {
		t.Fatal(err)
	}
	u, err := count(p.st.DB, "zenodo", "", now.UnixMilli())
	if err != nil || u.Pending != 1 || u.Reserved != 10 || u.Bytes != 10 {
		t.Fatal("lost reservation on settlement failure", u, err)
	}
	if err := p.finish(ev, 7, "TRANSFER", nil, 200); err != nil {
		t.Fatal(err)
	}
	end := now.UnixMilli()
	// The old binary sees a single conservative debit through settlement.
	var at, amount int64
	if err := p.st.DB.QueryRow("SELECT time,bytes FROM ledger WHERE id=?", ev.ID).Scan(&at, &amount); err != nil || at != end || amount != 7 {
		t.Fatal("unsafe rollback debit", at, amount, err)
	}
	ask := event{ID: ID(), Op: "lookup", Provider: "other"}
	if f := p.reserve(ask, Defaults, end-1); f == nil || f.Code != "CLOCK" {
		t.Fatal("accepted a rollback in the middle of a transfer", f)
	}
	u, err = count(p.st.DB, "zenodo", "", end)
	if err != nil || u.Latest != start || u.GlobalStart != start || u.ByteNext != end+day || u.FileNext != start+day {
		t.Fatal("merged payload and attempt ages", u, err)
	}
	if f := budget(Defaults, u, ask, end); f != nil {
		t.Fatal("pace incorrectly started at settlement", f)
	}
	for _, bad := range []string{"", "-1", "1.2", "0", "007", "+3", "not-a-time", "999999999999999999999", strconv.FormatInt(end+1, 10)} {
		if _, err = p.st.DB.Exec("UPDATE settings SET value=? WHERE key=?", []byte(bad), "dispatch:"+ev.ID); err != nil {
			t.Fatal(err)
		}
		if f := p.reserve(ask, Defaults, end); f == nil || f.Code != "LEDGER" {
			t.Fatal("malformed time accepted", f)
		}
		if p.Status("owner")["reason"] != "LEDGER" {
			t.Fatal("missing ledger warning")
		}
	}
}
