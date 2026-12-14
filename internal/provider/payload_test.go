// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"io"
	"net/http"
	"os"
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
