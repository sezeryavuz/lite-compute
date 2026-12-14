// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"io"
	"net/http"
	"net/netip"
	"os"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Metadata calls in controller tests use owner permissions and no reader.
func (p *Manager) Do(ctx context.Context, id, token string, a Action) (Map, *catalog.Object, *Fault) {
	return p.Dispatch(ctx, id, "", token, a, nil)
}

func setup(t *testing.T) (*Manager, *time.Time) {
	t.Helper()
	dir := t.TempDir()
	os.Chmod(dir, 0700)
	st, e := catalog.Open(dir, "small", true)
	if e != nil {
		t.Fatal(e)
	}
	t.Cleanup(st.Close)
	p, e := New(st, false, true)
	if e != nil {
		t.Fatal(e)
	}
	t.Cleanup(p.Close)
	now := time.Now()
	p.now = func() time.Time { return now }
	if _, f := p.Connect("owner", now.Unix()+100000, "", nil); f != nil {
		t.Fatal(f)
	}
	return p, &now
}
func TestInstallationWindows(t *testing.T) {
	p, now := setup(t)
	attempt := func(provider, op, search string, size int64) string {
		nowValue := now.UnixMilli()
		*now = now.Add(3 * time.Second)
		ev := event{ID: ID(), Provider: provider, Op: op, Search: search, Bytes: size}
		if f := p.reserve(ev, Defaults, nowValue); f != nil {
			return f.Code
		}
		if e := p.finish(ev, size, "complete", nil, 200); e != nil {
			t.Fatal(e)
		}
		return ""
	}
	for range 4 {
		if got := attempt("zenodo", "search", "study", 0); got != "" {
			t.Fatal(got)
		}
	}
	if got := attempt("zenodo", "lookup", "study", 0); got != "SEARCH_LIMIT" {
		t.Fatal(got)
	}
	for i := 4; i < 40; i++ {
		if got := attempt([]string{"zenodo", "other"}[i%2], "test", "", 0); got != "" {
			t.Fatal(i, got)
		}
	}
	if got := attempt("other", "test", "", 0); got != "METADATA_LIMIT" {
		t.Fatal(got)
	}
	if got := attempt("zenodo", "file", "", 64*MiB); got != "" {
		t.Fatal(got)
	}
	if got := attempt("other", "file", "", 64*MiB+1); got != "BYTE_LIMIT" {
		t.Fatal(got)
	}
	if got := attempt("other", "file", "", 64*MiB); got != "" {
		t.Fatal(got)
	}
	if got := attempt("zenodo", "file", "", 1); got != "TRANSFER_LIMIT" {
		t.Fatal(got)
	}
	u, e := count(p.st.DB, "zenodo", "", now.UnixMilli())
	if e != nil || u.Files != 2 || u.Bytes != 128*MiB || u.Metadata != 40 {
		t.Fatal(u, e)
	}
	if p.SetAllowance("owner", p.revision(), Defaults, true) != nil {
		t.Fatal("reset")
	}
	p2, e := New(p.st, false, true)
	if e != nil {
		t.Fatal(e)
	}
	defer p2.Close()
	if f := p2.reserve(event{ID: ID(), Op: "lookup"}, Defaults, now.UnixMilli()); f == nil || f.Code != "METADATA_LIMIT" {
		t.Fatal(f)
	}
	if f := p2.reserve(event{ID: ID(), Op: "lookup"}, Defaults, now.Add(-time.Hour).UnixMilli()); f == nil || f.Code != "CLOCK" {
		t.Fatal(f)
	}
	*now = now.Add(24 * time.Hour)
	if got := attempt("zenodo", "test", "", 0); got != "" {
		t.Fatal(got)
	}
}
func TestRaceAndCrash(t *testing.T) {
	p, now := setup(t)
	l := Defaults
	l.Metadata = 1
	var wg sync.WaitGroup
	ids := make(chan string, 20)
	for range 20 {
		wg.Go(func() {
			ev := event{ID: ID(), Provider: "zenodo", Op: "test"}
			if p.reserve(ev, l, now.UnixMilli()) == nil {
				ids <- ev.ID
			}
		})
	}
	wg.Wait()
	close(ids)
	if len(ids) != 1 {
		t.Fatal(len(ids))
	}
	u, _ := count(p.st.DB, "zenodo", "", now.UnixMilli())
	if u.Pending != 1 || u.Metadata != 1 {
		t.Fatal(u)
	}
	recovered, e := New(p.st, false, false)
	if e != nil {
		t.Fatal(e)
	}
	recovered.Close()
	u, _ = count(p.st.DB, "zenodo", "", now.UnixMilli())
	if u.Pending != 0 || u.Metadata != 1 {
		t.Fatal(u)
	}
}
func TestCooldown(t *testing.T) {
	p, now := setup(t)
	ms := now.UnixMilli()
	for _, v := range []string{"", "nonsense", "75", now.Add(80 * time.Second).UTC().Format(http.TimeFormat)} {
		h := http.Header{}
		h.Set("Retry-After", v)
		if cooldown(h, ms, 0, 1) < ms+60000 {
			t.Error(v)
		}
		h.Set("X-RateLimit-Reset", "2000000000")
		if cooldown(h, ms, 0, 1) < 2000000000000 {
			t.Error("earlier reset")
		}
	}
	ev := event{ID: ID(), Provider: "zenodo", Op: "search"}
	if f := p.reserve(ev, Defaults, ms); f != nil {
		t.Fatal(f)
	}
	if e := p.finish(ev, 0, "COOLDOWN", nil, 429); e != nil {
		t.Fatal(e)
	}
	if f := p.reserve(event{ID: ID(), Provider: "other", Op: "test"}, Defaults, ms+59999); f == nil || f.Code != "COOLDOWN" {
		t.Fatal(f)
	}
	u := usage{Latest: ms, GlobalStart: ms, SearchStart: ms}
	if f := budget(Defaults, u, ev, ms+2499); f == nil || f.Code != "SEARCH_RATE" {
		t.Fatal(f)
	}
	if f := budget(Defaults, u, ev, ms+2500); f != nil {
		t.Fatal(f)
	}
}
func TestDestinationAndVisibility(t *testing.T) {
	for _, v := range []string{"127.0.0.1", "::1", "::ffff:10.0.0.7", "0.0.0.0", "100.64.3.1", "169.254.169.254", "2001:db8::3", "224.0.0.1", "fd00::1"} {
		if public(netip.MustParseAddr(v)) {
			t.Error(v)
		}
	}
	for _, a := range []Action{{Op: "file"}, {Op: "lookup", Record: "https://example.org"}, {Op: "search", Term: "a:b", Size: 10, Page: 1}, {Op: "test", Record: "2"}, {Op: "delete"}} {
		if _, f := endpoint(a, Defaults); f == nil {
			t.Error(a)
		}
	}
	rec := wireRecord{ID: 1, DOI: ExampleDOI, Status: "published", Submitted: true, Files: []attachment{{File: File{Key: "table.csv", Size: 1, Checksum: "sha256:" + Sum(nil)}}}}
	rec.Metadata.License.ID = "CC0"
	rec.Metadata.Title = "Synthetic"
	rec.Metadata.Access = "restricted"
	if _, ok := rec.safe(); ok {
		t.Fatal("restricted")
	}
	rec.Metadata.Access = "open"
	if _, ok := rec.safe(); !ok {
		t.Fatal("eligible")
	}
	rec.Metadata.Title = "name@example.org"
	if _, ok := rec.safe(); ok {
		t.Fatal("contact leak")
	}
}

type wireFunc func(*http.Request) (*http.Response, error)

func (f wireFunc) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }
func TestCredentialAndDisconnect(t *testing.T) {
	p, now := setup(t)
	canary := []byte(ID() + ID())
	view, f := p.Connect("owner", now.Unix()+600, "", canary)
	if f != nil {
		t.Fatal(f)
	}
	handle := view["handle"].(string)
	if _, f := p.Connect("other", now.Unix()+60, handle, canary); f == nil {
		t.Fatal("wrong owner")
	}
	if p.Remove("other", handle) || p.Remove("owner", ID()) {
		t.Fatal("substitution")
	}
	a := Action{Op: "test"}
	preview, f := p.Preview("owner", a)
	if f != nil {
		t.Fatal(f)
	}
	old := p.current.sealed
	if _, f = p.Connect("owner", now.Unix()+60, handle, canary); f != nil {
		t.Fatal(f)
	}
	if !bytes.Equal(old, make([]byte, len(old))) {
		t.Fatal("stale material")
	}
	if _, _, f = p.Do(context.Background(), "owner", preview["confirmation"].(string), a); f == nil {
		t.Fatal("stale preview")
	}
	entered := make(chan struct{})
	p.wire = wireFunc(func(r *http.Request) (*http.Response, error) {
		if r.Header.Get("Authorization") != "Bearer "+string(canary) || strings.Contains(r.URL.String(), string(canary)) {
			t.Error("dispatch boundary")
		}
		close(entered)
		<-r.Context().Done()
		return nil, r.Context().Err()
	})
	preview, _ = p.Preview("owner", a)
	done := make(chan *Fault)
	go func() { _, _, f := p.Do(context.Background(), "owner", preview["confirmation"].(string), a); done <- f }()
	select {
	case <-entered:
	case <-time.After(2 * time.Second):
		t.Fatal("dispatch blocked")
	}
	p.Disconnect("owner")
	if f := <-done; f == nil || f.Code != "INTERRUPTED" {
		t.Fatal(f)
	}
	b, e := os.ReadFile(p.st.Root + "/catalog.sqlite")
	if e != nil || bytes.Contains(b, canary) || bytes.Contains(Canon(p.Status("owner")), canary) {
		t.Fatal("leak")
	}
}
func TestResponseControls(t *testing.T) {
	for _, status := range []int{301, 302, 307, 429, 503} {
		t.Run(http.StatusText(status), func(t *testing.T) {
			p, _ := setup(t)
			calls := 0
			p.wire = wireFunc(func(*http.Request) (*http.Response, error) {
				calls++
				return &http.Response{StatusCode: status, Header: http.Header{"Location": []string{"https://example.invalid"}}, Body: io.NopCloser(strings.NewReader("private text"))}, nil
			})
			a := Action{Op: "test"}
			preview, _ := p.Preview("owner", a)
			_, _, f := p.Do(context.Background(), "owner", preview["confirmation"].(string), a)
			if f == nil || calls != 1 || strings.Contains(f.Message, "private") {
				t.Fatal("response leak")
			}
		})
	}
}

type padding struct{}

func (padding) Read(b []byte) (int, error) {
	for i := range b {
		b[i] = '1'
	}
	return len(b), nil
}
func TestRealPayload(t *testing.T) {
	p, now := setup(t)
	size := int64(64 * MiB)
	stream := func() io.Reader { return io.MultiReader(strings.NewReader("a,b\n"), io.LimitReader(padding{}, size-4)) }
	h := sha256.New()
	io.Copy(h, stream())
	file := File{Key: "table.csv", Size: size, Checksum: "sha256:" + hex.EncodeToString(h.Sum(nil))}
	for range 2 {
		ev := event{ID: ID(), Provider: "zenodo", Op: "file", Bytes: size}
		if f := p.reserve(ev, Defaults, now.UnixMilli()); f != nil {
			t.Fatal(f)
		}
		hold, err := p.st.ReserveUpload(size)
		if err != nil {
			t.Fatal(err)
		}
		o, n, f := receive(p.st, hold, stream(), file)
		hold.Release()
		if f != nil || n != size || !p.st.Valid(o) {
			t.Fatal(f, n)
		}
		if e := p.finish(ev, n, "complete", nil, 200); e != nil {
			t.Fatal(e)
		}
		*now = now.Add(2 * time.Second)
	}
	hold, err := p.st.ReserveUpload(size)
	if err != nil {
		t.Fatal(err)
	}
	defer hold.Release()
	if _, n, f := receive(p.st, hold, strings.NewReader("a,b"), file); f == nil || n != 3 {
		t.Fatal(f, n)
	}
	file.Size = 4
	if _, _, f := receive(p.st, hold, strings.NewReader("a,b\n"), file); f == nil {
		t.Fatal("checksum")
	}
}
