// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"errors"
	"io"
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestBundleFramesAndInterruption(t *testing.T) {
	st := &Store{Root: t.TempDir()}
	if err := os.Mkdir(filepath.Join(st.Root, "objects"), 0700); err != nil {
		t.Fatal(err)
	}
	obj := Object{ID: ID(), Bytes: 4}
	if err := os.WriteFile(st.Path(obj), []byte("data"), 0600); err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	reader := func() *bundleReader {
		return &bundleReader{ctx: ctx, store: st, items: []payload{{data: []byte("source-01.csv 4\n")}, {obj: obj}, {data: []byte("result.json 2\n{}")}}}
	}
	all := reader()
	raw, err := io.ReadAll(all)
	if err != nil || string(raw) != "source-01.csv 4\ndataresult.json 2\n{}" || all.file != nil {
		t.Fatal("framing")
	}
	obj.Bytes++
	tooShort := reader()
	defer tooShort.closeFile()
	partial, err := io.ReadAll(tooShort)
	if !errors.Is(err, io.ErrUnexpectedEOF) || string(partial) != "source-01.csv 4\ndata" {
		t.Fatal("read past truncation")
	}
	empty := &bundleReader{ctx: ctx, items: []payload{{}, {data: []byte("unexpected")}}}
	if _, err := io.ReadAll(empty); !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatal("empty frame")
	}
	next := reader()
	cancel()
	if data, err := io.ReadAll(next); !errors.Is(err, context.Canceled) || len(data) != 0 {
		t.Fatal("canceled before read")
	}
}
