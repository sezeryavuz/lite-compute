// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"os"
	"strings"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Advance only the expiry clock. At the intervention point rename and
// both directory syncs have completed, but no catalogue link exists yet.
func TestCleanupWhilePublishing(t *testing.T) {
	for _, mode := range []string{"routine", "pressure"} {
		t.Run(mode, func(t *testing.T) {
			s := openTest(t)
			d, input, source := saveFixture(t, s, "original")
			trash, e := s.Save(strings.NewReader("old"), MiB)
			require(t, e)
			r, e := s.ReserveWorker(MiB, "csv@1.0.0")
			require(t, e)
			defer r.Release()
			table, e := r.Save(strings.NewReader("new table"), 256)
			require(t, e)
			membership, e := r.Save(strings.NewReader("positions"), 256)
			require(t, e)

			later := Now() + 48*3600
			pressure := mode == "pressure"
			preview, e := s.cleanupAt(true, "", pressure, later)
			require(t, e)
			if !s.Valid(trash) || !s.Valid(table) || !s.Valid(membership) {
				t.Fatal("preview changed files")
			}
			applied, e := s.cleanupAt(false, preview.Revision, pressure, later)
			require(t, e)
			if s.Valid(trash) || !s.Valid(source) {
				t.Fatal("unrelated cleanup changed")
			}
			if got := applied.Classes["unreferenced"]; got != (Class{Count: 1, Bytes: trash.Bytes}) || !s.Valid(table) || !s.Valid(membership) {
				t.Errorf("cleanup included a live object between rename and attachment: %+v", got)
			}
			id := ID()
			require(t, r.Publish(func(tx *sql.Tx) error {
				v := Version{
					ID: id, Dataset: d, Inputs: []string{input}, Material: table, Membership: membership,
					Table: Table{Rows: 1, Typed: Sum([]byte("new table")), Schema: Schema{Format: "parquet"}},
				}
				if e := Put(tx, id, "version", d, v, 0, input); e != nil {
					return e
				}
				if e := Attach(tx, id, "material", table); e != nil {
					return e
				}
				return Attach(tx, id, "membership", membership)
			}))
			r.Release()
			require(t, s.Verify())
			root := s.Root
			s.Close()
			reopened, e := Open(root, "", false)
			require(t, e)
			defer reopened.Close()
			if !reopened.Valid(source) || !reopened.Valid(table) || !reopened.Valid(membership) {
				t.Fatal("missing after reopen")
			}
		})
	}
}

func TestCleanupAfterAbortedPublication(t *testing.T) {
	s := openTest(t)
	r, e := s.ReserveUpload(MiB)
	require(t, e)
	defer r.Release()
	o, e := r.Save(strings.NewReader("discard after rollback"), 256)
	require(t, e)
	if err := r.Publish(func(tx *sql.Tx) error { return ErrConflict }); !errors.Is(err, ErrConflict) {
		t.Fatal(err)
	}
	f, e := os.Stat(s.Path(o))
	require(t, e)
	deadline := f.ModTime().Unix() + graceSeconds
	preview, e := s.cleanupAt(true, "", false, deadline)
	require(t, e)
	if preview.Classes["unreferenced"].Count != 0 {
		t.Error("still reserved")
	}
	r.Release()
	r.Release()
	_, e = s.cleanupAt(false, preview.Revision, false, deadline)
	if !errors.Is(e, ErrConflict) || !s.Valid(o) {
		t.Fatal("release did not invalidate preview")
	}
	_, e = s.cleanupAt(false, "", true, deadline-1)
	require(t, e)
	if !s.Valid(o) {
		t.Fatal("expired early")
	}
	result, e := s.cleanupAt(false, "", true, deadline)
	require(t, e)
	if result.Classes["unreferenced"] != (Class{Count: 1, Bytes: o.Bytes}) || s.Valid(o) {
		t.Fatal("unused file did not expire")
	}
	require(t, s.Verify())
}

// Race real cleanup transactions against publication and release. Before
// the transaction, the reservation must protect the file. Afterwards,
// the committed reference must take over without a gap.
func TestCleanupRacesPublication(t *testing.T) {
	s := openTest(t)
	d, _, _ := saveFixture(t, s, "original")
	past := time.Now().Add(-2 * time.Hour)
	for i := range 12 {
		claim, e := s.ReserveUpload(MiB)
		require(t, e)
		raw, e := claim.Save(strings.NewReader("unchanged"), 256)
		require(t, e)
		require(t, os.Chtimes(s.Path(raw), past, past))
		start := make(chan struct{})
		done := make(chan error, 1)
		go func() {
			<-start
			err := claim.Publish(func(tx *sql.Tx) error {
				id := ID()
				v := Version{ID: id, Dataset: d, Raw: raw, Table: Table{Rows: 1, Typed: Sum([]byte("unchanged")), Schema: Schema{Format: "csv@1.0.0"}}}
				if err := Put(tx, id, "version", d, v, 0); err != nil {
					return err
				}
				return Attach(tx, id, "raw", raw)
			})
			claim.Release()
			done <- err
		}()
		close(start)
		applied, err := s.Cleanup(false, "", i%2 == 0)
		require(t, <-done)
		require(t, err)
		if applied.Classes["unreferenced"].Count != 0 || !s.Valid(raw) {
			t.Fatal("publication lost", i)
		}
	}
	require(t, s.Verify())
	if s.Space().Reserved != 0 {
		t.Fatal("capacity leak")
	}
	s.publishing.Range(func(key, value any) bool {
		t.Error("name retained after release")
		return false
	})
}
