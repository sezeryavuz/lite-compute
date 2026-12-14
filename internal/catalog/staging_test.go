// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"errors"
	"io"
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type byteCycle struct{ offset int64 }

func (r *byteCycle) Read(buf []byte) (int, error) {
	// Cross every 32 MiB boundary with a non-page-sized fragment.
	n := min(len(buf), 31337)
	for i := range n {
		buf[i] = byte(r.offset + int64(i))
	}
	r.offset += int64(n)
	return n, nil
}

type disconnectedSource struct{}

func (disconnectedSource) Read([]byte) (int, error) {
	return 0, io.ErrUnexpectedEOF
}

func TestStagingBoundaries(t *testing.T) {
	s := openTest(t)
	const limit = 65*MiB + 17
	first := io.LimitReader(&byteCycle{}, 33*MiB)
	if _, err := s.Save(io.MultiReader(first, disconnectedSource{}), limit); !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatal("interrupted source", err)
	}
	if _, err := s.Save(&byteCycle{}, 32*MiB); err == nil || err.Error() != "SOURCE_SIZE" {
		t.Fatal("late byte beyond allowance", err)
	}
	for _, name := range []string{"staging", "objects"} {
		names, err := os.ReadDir(filepath.Join(s.Root, name))
		require(t, err)
		if len(names) != 0 {
			t.Fatal("orphan after rejection", name)
		}
	}
	if x := s.Space(); x.Reserved != 0 || x.Physical != 0 {
		t.Fatal("reservation retained")
	}
	obj, err := s.Save(io.LimitReader(&byteCycle{}, limit), limit)
	require(t, err)
	// Independent SHA-256 of bytes(range(256)) repeated, then 0 through 16.
	if obj.Bytes != limit || obj.SHA != "9351ec58b4992a096e0bd0d073fa651aee133083ca6093828c550d011269c791" || !s.Valid(obj) {
		t.Fatal("unaligned staging changed source bytes")
	}
}
