// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"os"
	"testing"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func transferExample(t *testing.T, p *Manager, now *time.Time) Action {
	t.Helper()
	d := catalog.Dataset{ID: ID(), Title: "Test", Rights: catalog.Rights{
		Fetch: true, Version: ExampleDOI, Source: "Zenodo", Process: true, Retain: true, License: "CC0-1.0",
	}}
	if _, err := p.st.DB.Exec("INSERT INTO datasets(id,doc,created,expires) VALUES(?,?,?,?)", d.ID, Canon(d), Now(), 0); err != nil {
		t.Fatal(err)
	}
	start := time.Now()
	p.now = func() time.Time { return now.Add(time.Since(start)) }
	ctx := context.Background()
	lookup := Action{Op: "lookup", Record: "1"}
	view, f := p.Preview("owner", lookup)
	if f != nil {
		t.Fatal(f)
	}
	metadata, _, f := p.Do(ctx, "owner", view["confirmation"].(string), lookup)
	if f != nil {
		t.Fatal(f)
	}
	item := metadata["record"].(Record)
	*now = now.Add(2 * time.Second)
	return Action{Op: "file", Record: "1", Dataset: d.ID, File: &item.Files[0], Metadata: item.Digest, DOI: item.DOI}
}

func TestReservationDuringFileInspection(t *testing.T) {
	p, now := setup(t)
	a := transferExample(t, p, now)
	view, f := p.Preview("owner", a)
	if f != nil {
		t.Fatal(f)
	}
	r, e := p.st.ReserveWorker(a.File.ReviewBytes(), a.File.Format())
	if e != nil {
		t.Fatal(e)
	}
	defer r.Release()
	_, raw, f := p.Dispatch(context.Background(), "owner", "", view["confirmation"].(string), a, r)
	if f != nil || raw == nil {
		t.Fatal(f)
	}
	// Simulate a clock jump after receipt, before the API starts inspection.
	old := now.Add(-2 * time.Hour)
	if err := os.Chtimes(p.st.Path(*raw), old, old); err != nil {
		t.Fatal(err)
	}
	preview, e := p.st.Cleanup(true, "", true)
	if e != nil {
		t.Fatal(e)
	}
	applied, e := p.st.Cleanup(false, preview.Revision, true)
	if e != nil || applied.Classes["unreferenced"].Count != 0 || !p.st.Valid(*raw) {
		t.Fatal("inspection lost the provider object", e)
	}
	if p.st.Space().Reserved != 65536 {
		t.Fatal("reader allowance lost or counted twice")
	}
	r.Release()
	expired, e := p.st.Cleanup(false, "", true)
	if e != nil || expired.Classes["unreferenced"].Bytes != a.File.Size || p.st.Valid(*raw) {
		t.Fatal("unattached transfer survived release", e)
	}
	u := p.Status("owner")["usage"].(usage)
	if u.Files != 1 || u.Metadata != 2 || u.Bytes != a.File.Size || u.Pending != 0 {
		t.Fatal("incorrect transfer accounting")
	}
}

func TestNoProviderDebitWithoutInspectionSpace(t *testing.T) {
	p, now := setup(t)
	file := transferExample(t, p, now)
	need := int64(65536 + len(sample))
	if file.File.ReviewBytes() != need || (*File)(nil).ReviewBytes() != 0 || (&File{Size: 1 << 62}).ReviewBytes() != 0 {
		t.Fatal("invalid file reservation")
	}
	other, _ := setup(t)
	invalid := []string{"missing", "upload only", "other library", "released", "one byte short", "exact worker"}
	for _, name := range invalid {
		t.Run(name, func(t *testing.T) {
			view, f := p.Preview("owner", file)
			if f != nil {
				t.Fatal(f)
			}
			var hold *catalog.Reservation
			var err error
			switch name {
			case "missing":
			case "upload only":
				hold, err = p.st.ReserveUpload(need)
			case "other library":
				hold, err = other.st.ReserveWorker(need, "csv")
			case "released":
				hold, err = p.st.ReserveWorker(need, "csv")
			case "one byte short":
				hold, err = p.st.ReserveWorker(need-1, "csv")
			case "exact worker":
				hold, err = p.st.ReserveWorker(need, "csv@1.0.0")
			}
			if err != nil {
				t.Fatal(err)
			}
			if hold != nil {
				defer hold.Release()
				if name == "released" {
					hold.Release()
				}
			}
			_, raw, f := p.Dispatch(context.Background(), "owner", "", view["confirmation"].(string), file, hold)
			if raw != nil || f == nil || f.Code != "DISK_RESERVE" {
				t.Fatal("required reader check missed", f)
			}
			u := p.Status("owner")["usage"].(usage)
			if u.Files != 0 || u.Metadata != 1 || u.Bytes != 0 || u.Pending != 0 {
				t.Fatal("dispatch without space")
			}
		})
	}
	if p.st.Space().Reserved != 0 || other.st.Space().Reserved != 0 {
		t.Fatal("reservation survived refusal")
	}
}
