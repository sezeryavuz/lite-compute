// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"bytes"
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
