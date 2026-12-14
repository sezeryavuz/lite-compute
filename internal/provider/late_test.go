// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"net/http"
	"testing"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A preview does not hold capacity. Another connection can use the final
// transfer or byte before the operator confirms the earlier selection.
func TestNoRefreshAfterCapacitySpent(t *testing.T) {
	for _, limit := range []string{"TRANSFER_LIMIT", "BYTE_LIMIT"} {
		t.Run(limit, func(t *testing.T) {
			p, now := setup(t)
			id := ID()
			d := catalog.Dataset{ID: id, Title: "Synthetic", Rights: catalog.Rights{
				Fetch: true, Version: ExampleDOI, Source: "Zenodo", Process: true, Retain: true, License: "CC0-1.0",
			}}
			if _, e := p.st.DB.Exec("INSERT INTO datasets(id,doc,created,expires) VALUES(?,?,?,?)", id, Canon(d), Now(), 0); e != nil {
				t.Fatal(e)
			}
			source, _, _ := openExample()
			lookup := Action{Op: "lookup", Record: "1"}
			out, f := project(Canon(source), lookup)
			if f != nil {
				t.Fatal(f)
			}
			p.recordReview("owner", lookup, out)
			item := out["record"].(Record)
			a := Action{Op: "file", Record: lookup.Record, Dataset: id, File: &item.Files[0], Metadata: item.Digest, DOI: item.DOI}
			if limit == "TRANSFER_LIMIT" {
				p.operator.Transfers = 1
			} else {
				p.operator.Bytes = a.File.Size + 2
			}
			view, f := p.Preview("owner", a)
			if f != nil {
				t.Fatal(f)
			}
			// A concurrent action spent exactly one more byte than would
			// allow the pending file, or the final transfer slot.
			ev := event{ID: ID(), Provider: "other", Op: "file", Bytes: 3}
			if f = p.reserve(ev, p.effective(), now.UnixMilli()); f != nil {
				t.Fatal(f)
			}
			if e := p.finish(ev, ev.Bytes, "complete", nil, 200); e != nil {
				t.Fatal(e)
			}
			*now = now.Add(2 * time.Second)
			calls := 0
			p.wire = wireFunc(func(*http.Request) (*http.Response, error) {
				calls++
				return nil, context.Canceled
			})
			hold, err := p.st.ReserveWorker(a.File.ReviewBytes(), a.File.Format())
			if err != nil {
				t.Fatal(err)
			}
			defer hold.Release()
			_, obj, f := p.Dispatch(context.Background(), "owner", "", view["confirmation"].(string), a, hold)
			u, e := count(p.st.DB, "zenodo", "", now.UnixMilli())
			if e != nil || obj != nil || f == nil || f.Code != limit || calls != 0 || u.Metadata != 0 || u.Files != 1 || u.Bytes != 3 || u.Pending != 0 {
				t.Fatalf("failure=%v sends=%d metadata=%d files=%d bytes=%d pending=%d", f, calls, u.Metadata, u.Files, u.Bytes, u.Pending)
			}
			_, _, f = p.Dispatch(context.Background(), "owner", "", view["confirmation"].(string), a, hold)
			if f == nil || f.Code != "CONFIRMATION" || calls != 0 {
				t.Fatal("replayed confirmation", f)
			}
		})
	}
}
