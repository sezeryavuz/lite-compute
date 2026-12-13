// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"testing"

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
