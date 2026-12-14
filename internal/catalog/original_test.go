// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"io"
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestOriginalReadRetainsEveryByte(t *testing.T) {
	s := openTest(t)
	const limit = 65*MiB + 17
	obj, err := s.Save(io.LimitReader(&byteCycle{}, limit), limit)
	require(t, err)
	// Match the independent digest in the staging boundary case.
	if obj.SHA != "9351ec58b4992a096e0bd0d073fa651aee133083ca6093828c550d011269c791" {
		t.Fatal("source digest")
	}
	done := s.BeginSourceRead(obj)
	if done == nil {
		t.Fatal("unavailable")
	}
	// A failed validation and a subsequent complete read must see the
	// same immutable data. No outcome can release the saved object.
	done()
	done()
	if !s.Valid(obj) {
		t.Fatal("changed after interruption")
	}
	again := s.BeginSourceRead(obj)
	if again == nil {
		t.Fatal("missing after interruption")
	}
	f, err := os.Open(s.Path(obj))
	require(t, err)
	again()
	sum, n, err := Hash(f)
	require(t, err)
	require(t, f.Close())
	if n != limit || sum != obj.SHA || !s.Valid(obj) {
		t.Fatal("different data")
	}
}

func TestOriginalReadChecksBeforeConsumption(t *testing.T) {
	s := openTest(t)
	_, _, obj := saveFixture(t, s, "exact bytes")
	if s.BeginSourceRead(Object{ID: ID()}) != nil || !s.Healthy() {
		t.Fatal("unreferenced input")
	}
	require(t, os.WriteFile(s.Path(obj), []byte("other bytes"), 0600))
	if s.BeginSourceRead(obj) != nil || s.Healthy() {
		t.Fatal("corrupt input")
	}
}

func TestOriginalReadRejectsAliases(t *testing.T) {
	for _, link := range []bool{true, false} {
		s := openTest(t)
		_, _, obj := saveFixture(t, s, "exact bytes")
		dest := s.Path(obj)
		alt := filepath.Join(t.TempDir(), "other")
		if link {
			require(t, os.Rename(dest, alt))
			require(t, os.Symlink(alt, dest))
		} else {
			require(t, os.Link(dest, alt))
		}
		if s.BeginSourceRead(obj) != nil || s.Healthy() {
			t.Fatal("alias accepted")
		}
	}
}
