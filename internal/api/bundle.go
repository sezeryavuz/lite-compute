// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"os"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A download needs no export copy on disk and keeps at most one source
// descriptor open. A short read must never shift the next frame to fill
// the gap. The client can detect interruption using the advertised length.
type bundleReader struct {
	ctx    context.Context
	store  *Store
	items  []payload
	file   *os.File
	reader io.Reader
	left   int64
}

func (b *bundleReader) closeFile() {
	if b.file != nil {
		_ = b.file.Close()
		b.file = nil
	}
}

func (b *bundleReader) Read(p []byte) (int, error) {
	if e := b.ctx.Err(); e != nil {
		return 0, e
	}
	if b.left == 0 {
		b.closeFile()
		if len(b.items) == 0 {
			return 0, io.EOF
		}
		item := b.items[0]
		b.items = b.items[1:]
		b.reader = bytes.NewReader(item.data)
		b.left = int64(len(item.data))
		if item.obj.ID != "" {
			f, e := os.Open(b.store.Path(item.obj))
			if e != nil {
				return 0, e
			}
			b.file = f
			b.reader = f
			b.left = item.obj.Bytes
		}
		if b.left <= 0 {
			return 0, io.ErrUnexpectedEOF
		}
	}
	size := min(int64(len(p)), b.left)
	n, e := io.ReadFull(b.reader, p[:size])
	b.left -= int64(n)
	if e != nil {
		return n, io.ErrUnexpectedEOF
	}
	return n, nil
}

func (s *Service) bundle(ctx context.Context, c *call, m manifest, parts map[string]payload) answer {
	reader := &bundleReader{ctx: ctx, store: s.store}
	defer reader.closeFile()
	var size int64
	add := func(name string, item payload, n int64) {
		header := fmt.Appendf(nil, "%s %d\n", name, n)
		reader.items = append(reader.items, payload{data: header}, item)
		size += int64(len(header)) + n
	}
	control := func(name string, data []byte) { add(name, payload{data: data}, int64(len(data))) }
	if len(m.Parts) < 1 || len(m.Parts) > 68 {
		return storage()
	}
	control("manifest.json", Canon(m))
	for _, p := range m.Parts {
		if ctx.Err() != nil {
			return hidden()
		}
		item, ok := parts[p.Label]
		if !ok || p.Bytes < 1 {
			return storage()
		}
		if item.obj.ID != "" {
			if item.obj.Bytes != p.Bytes || item.obj.SHA != p.SHA || !s.store.Valid(item.obj) {
				return storage()
			}
		} else if int64(len(item.data)) != p.Bytes || Sum(item.data) != p.SHA {
			return storage()
		}
		add(p.Label, item, p.Bytes)
	}
	control("checksums.sha256", checks(m))
	return stream(ctx, c, m.Mode+".lcr", size, reader)
}
