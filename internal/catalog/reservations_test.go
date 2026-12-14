// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"bytes"
	"database/sql"
	"errors"
	"io"
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func (s *Store) Save(src io.Reader, limit int64) (Object, error) {
	r, e := s.ReserveUpload(limit)
	if e != nil {
		return Object{}, e
	}
	defer r.Release()
	return r.Save(src, limit)
}

func TestScratchCapacity(t *testing.T) {
	for _, c := range []struct {
		name         string
		light, heavy int
		peak         int64
	}{
		{"small", 0, 0, 0}, {"small", 5, 0, 64}, {"small", 1, 4, 512},
		{"laptop", 10, 0, 128}, {"laptop", 9, 1, 1024},
		{"large", 32, 0, 256}, {"large", 5, 2, 2*8192 + 128}, {"large", 12, 24, 4 * 8192},
	} {
		if got := (workload{c.light, c.heavy}).peak(Profiles[c.name]); got != c.peak*MiB {
			t.Fatal(c, got)
		}
	}
}
func TestWorkAccounting(t *testing.T) {
	s := openTest(t)
	var pending []*Reservation
	for i := range 5 {
		r, e := s.ReserveWorker(5*MiB, "csv")
		require(t, e)
		pending = append(pending, r)
		usage := s.Space()
		if usage.Reserved != int64(i+1)*5*MiB || usage.ScratchReserved != 512*MiB || usage.Physical != usage.Reserved+512*MiB+journalBytes {
			t.Fatal("simultaneous job accounting", usage)
		}
	}
	first := pending[0]
	folder, e := first.Scratch()
	require(t, e)
	file := filepath.Join(folder, "detail")
	require(t, os.WriteFile(file, bytes.Repeat([]byte{123}, MiB), 0600))
	before := s.Space()
	if before.Scratch != MiB || before.ScratchReserved != 511*MiB {
		t.Fatal("allocated scratch counted twice", before)
	}
	obj, e := first.SaveFile(file, MiB)
	require(t, e)
	after := s.Space()
	if !s.Valid(obj) || after.Available != before.Available || after.Disconnected != MiB || after.Reserved != 24*MiB || after.Physical != before.Physical-MiB {
		t.Fatal("staging or publication counted twice", after)
	}
	if _, e := first.SaveFile(s.Path(obj), MiB); e == nil {
		t.Fatal("outside worker directory")
	}
	if _, e := first.Save(bytes.NewReader(nil), 5*MiB); e == nil {
		t.Fatal("unreserved second object")
	}
	require(t, os.RemoveAll(folder))
	for _, r := range pending {
		r.Release()
		r.Release()
	}
	if x := s.Space(); x.Physical != 0 || x.Reserved != 0 || x.ScratchReserved != 0 || x.Control != controlBytes {
		t.Fatal("leak", x)
	}
	if _, e = first.Scratch(); e == nil {
		t.Fatal("reused reservation")
	}
}

func TestLateAdmission(t *testing.T) {
	s := openTest(t)
	r, e := s.ReserveUpload(MiB)
	require(t, e)
	defer r.Release()
	id := ID()
	update := func(bytes int) func(*sql.Tx) error {
		return func(tx *sql.Tx) error {
			_, e := tx.Exec("INSERT INTO events VALUES(?,?,?,CAST(zeroblob(?) AS TEXT))", id, "test", Now(), bytes)
			return e
		}
	}
	expect := func(err error, code string) {
		t.Helper()
		var fault *Fault
		if !errors.As(err, &fault) || fault.Code != code {
			t.Fatalf("want %s, got %v", code, err)
		}
		var count int
		if s.DB.QueryRow("SELECT count(*) FROM events WHERE id=?", id).Scan(&count) != nil || count != 0 {
			t.Fatal("partial record")
		}
	}
	expect(r.Publish(update(2*MiB)), "SAVED_LIMIT")
	reserve := s.Limits.Reserve
	expect(r.Publish(func(tx *sql.Tx) error {
		if e := update(10)(tx); e != nil {
			return e
		}
		s.Limits.Reserve = s.Free() + MiB
		return nil
	}), "DISK_RESERVE")
	s.Limits.Reserve = reserve
	before := s.Space()
	require(t, r.Publish(update(MiB/4)))
	after := s.Space()
	if after.Catalogue <= before.Catalogue || after.Available != before.Available {
		t.Fatal("allocated pages double counted", before, after)
	}
	r.Release()
	if r.Publish(update(0)) == nil {
		t.Fatal("late publish")
	}
}

func TestProtectedControl(t *testing.T) {
	s := openTest(t)
	allowance := controlFloor(s.Limits.Saved)
	if allowance != controlBytes {
		t.Fatal("incorrect emergency margin", allowance)
	}
	const fill = 64 * 1024
	write := func(n int) func(*sql.Tx) error {
		return func(tx *sql.Tx) error {
			_, e := tx.Exec("INSERT INTO events VALUES(?,?,?,CAST(zeroblob(?) AS TEXT))", ID(), "control", Now(), n)
			return e
		}
	}
	r, e := s.ReserveUpload(s.Space().Available)
	require(t, e)
	defer r.Release()
	if _, e = s.ReserveUpload(1); e == nil {
		t.Fatal("normal writer used control allowance")
	}
	// Reject a large write even with otherwise empty control space.
	if e = s.Control(true, write(MiB)); e == nil {
		t.Fatal("oversized control record")
	}
	count := 0
	for ; count < 200; count++ {
		if e = s.Control(false, write(fill)); e != nil {
			break
		}
	}
	var cap *Fault
	if count == 0 || count == 200 || !errors.As(e, &cap) || cap.Code != "SAVED_LIMIT" {
		t.Fatal(count, e)
	}
	require(t, s.Control(true, write(fill)))
	if x := s.Space(); x.SavedControl <= 0 || x.SavedControl >= allowance/8+2*fill || x.Available != 0 || x.Reserved+x.Saved+x.SavedControl != s.Limits.Saved {
		t.Fatal(x)
	}
	r.Release()
	require(t, s.Control(false, write(fill)))
}
