// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"context"
	"errors"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"io"
	"os"
	"strings"
	"testing"
)

func TestVerifiedLinesCheckTail(t *testing.T) {
	s := openTest(t)
	_, _, o := saveFixture(t, s, "a\nb\nc\nd\n")
	for _, tc := range []struct {
		off, n int
		want   string
	}{{0, 2, "ab"}, {1, 3, "bcd"}, {3, 1, "d"}, {4, 8, ""}, {MaxJSONInteger, 200, ""}} {
		rows, total, e := s.ReadLines(t.Context(), o, tc.off, tc.n)
		require(t, e)
		var got strings.Builder
		for _, r := range rows {
			got.Write(r)
		}
		if got.String() != tc.want || total != 4 {
			t.Fatal("wrong slice", tc)
		}
	}
	ctx, stop := context.WithCancel(t.Context())
	stop()
	rows, total, e := s.ReadLines(ctx, o, 0, 1)
	if !errors.Is(e, context.Canceled) || len(rows) != 0 || total != 0 || !s.Healthy() {
		t.Fatal("cancellation must preserve the library")
	}
	// A changed last byte outside the requested page invalidates the whole answer.
	require(t, os.WriteFile(s.Path(o), []byte("a\nb\nc\ne\n"), 0600))
	rows, total, e = s.ReadLines(t.Context(), o, 0, 1)
	if !errors.Is(e, ErrStorage) || len(rows) != 0 || total != 0 || s.Healthy() {
		t.Fatal("partial response after damage")
	}
}

type stopWindow struct {
	reader io.Reader
	stop   context.CancelFunc
}

func (w stopWindow) Read(b []byte) (int, error) {
	w.stop()
	return w.reader.Read(b)
}

func TestLineWindowIsBoundedAndInterruptible(t *testing.T) {
	line := strings.Repeat("a", MiB/2-1) + "\n"
	data := line + line + "b\nc\n"
	obj := Object{Bytes: int64(len(data)), SHA: Sum([]byte(data))}
	read := func(ctx context.Context, r io.Reader, offset, limit int) ([][]byte, int, error) {
		return readLines(ctx, r, obj, offset, limit)
	}
	rows, n, e := read(t.Context(), strings.NewReader(data), 0, 200)
	require(t, e)
	if len(rows) != 2 || n != 4 || string(rows[0]) != line[:len(line)-1] {
		t.Fatal("incorrect byte boundary")
	}
	rows, n, e = read(t.Context(), strings.NewReader(data), 2, 200)
	require(t, e)
	if len(rows) != 2 || n != 4 || string(rows[0]) != "b" || string(rows[1]) != "c" {
		t.Fatal("incorrect continuation")
	}
	// Do not cherry-pick later small records after a row that will not fit.
	data = "a\n" + line + line + "c\n"
	obj = Object{Bytes: int64(len(data)), SHA: Sum([]byte(data))}
	rows, n, e = read(t.Context(), strings.NewReader(data), 0, 4)
	require(t, e)
	if len(rows) != 2 || n != 4 || len(rows[1]) != MiB/2-1 {
		t.Fatal("skipped oversized continuation")
	}
	ctx, stop := context.WithCancel(t.Context())
	r := io.MultiReader(strings.NewReader(data[:2]), stopWindow{strings.NewReader(data[2:]), stop})
	rows, n, e = read(ctx, r, 0, 1)
	if !errors.Is(e, context.Canceled) || rows != nil || n != 0 {
		t.Fatal("stopped scan returned data")
	}
	for _, bad := range []string{data[:len(data)-1], data + "d", strings.Repeat("d", len(data))} {
		rows, n, e = read(t.Context(), strings.NewReader(bad), 0, 1)
		if e == nil || rows != nil || n != 0 {
			t.Fatal("damaged scan returned data")
		}
	}
}

func TestVerifiedLinesRejectAliases(t *testing.T) {
	for _, soft := range []bool{true, false} {
		s := openTest(t)
		_, _, o := saveFixture(t, s, "a\nb\n")
		file := s.Path(o)
		alt := file + ".other"
		if soft {
			require(t, os.Rename(file, alt))
			require(t, os.Symlink(alt, file))
		} else {
			require(t, os.Link(file, alt))
		}
		rows, n, e := s.ReadLines(t.Context(), o, 0, 1)
		if e == nil || rows != nil || n != 0 || s.Healthy() {
			t.Fatal("aliased diagnostic file accepted")
		}
	}
}

func TestLineWindowLimits(t *testing.T) {
	s := openTest(t)
	lines := strings.Repeat("a", MiB-1) + "\n"
	for _, tc := range []struct {
		body    string
		tooLong bool
	}{{"", false}, {lines, false}, {"a" + lines, true}} {
		o, e := s.Save(strings.NewReader(tc.body), 2*MiB)
		require(t, e)
		rows, total, e := s.ReadLines(t.Context(), o, 0, 1)
		if tc.tooLong {
			if !errors.Is(e, ErrLineSize) || rows != nil || total != 0 || !s.Healthy() {
				t.Fatal("oversized line must block the response")
			}
		} else {
			require(t, e)
			if total != len(rows) || total != len(tc.body)/MiB {
				t.Fatal("valid boundary refused")
			}
		}
	}
	_, _, o := saveFixture(t, s, "sample\n")
	for _, req := range [][2]int{{-1, 1}, {0, -1}, {0, 0}, {0, 201}} {
		rows, total, e := s.ReadLines(t.Context(), o, req[0], req[1])
		if e == nil || rows != nil || total != 0 || !s.Healthy() {
			t.Fatal("invalid request")
		}
	}
}
