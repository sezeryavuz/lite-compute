// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

var ErrLineSize = errors.New("saved line exceeds the page limit")

// ReadLines checks the complete immutable object on the descriptor from
// which it copies a contiguous page. Return no bytes until the tail has
// also been checked. A caller may decode the selected lines afterwards.
func (s *Store) ReadLines(ctx context.Context, o Object, offset, limit int) ([][]byte, int, error) {
	if err := ctx.Err(); err != nil {
		return nil, 0, err
	}
	if offset < 0 || limit < 1 || limit > 200 || o.Bytes < 0 || o.Bytes > 256*MiB {
		return nil, 0, ErrStorage
	}
	f := s.openObject(o)
	if f == nil {
		s.checkMissing(o)
		return nil, 0, ErrStorage
	}
	defer f.Close()
	page, count, err := readLines(ctx, f, o, offset, limit)
	if errors.Is(err, ErrStorage) {
		s.checkMissing(o)
	}
	return page, count, err
}

type pageReader struct {
	ctx context.Context
	r   io.Reader
}

func (r pageReader) Read(buf []byte) (int, error) {
	if err := r.ctx.Err(); err != nil {
		return 0, err
	}
	return r.r.Read(buf)
}

func readLines(ctx context.Context, src io.Reader, o Object, offset, limit int) ([][]byte, int, error) {
	digest := sha256.New()
	input := &io.LimitedReader{R: pageReader{ctx, src}, N: o.Bytes + 1}
	scanner := bufio.NewScanner(io.TeeReader(input, digest))
	scanner.Buffer(make([]byte, 64<<10), MiB)
	rows := make([][]byte, 0, limit)
	count, remaining := 0, MiB
	for scanner.Scan() {
		if err := ctx.Err(); err != nil {
			return nil, 0, err
		}
		if count >= offset && len(rows) < limit && remaining > 0 {
			line := scanner.Bytes()
			// Charge the newline too. Once the next line will not fit, keep
			// counting and hashing but never substitute a shorter record.
			if len(line)+1 > remaining {
				remaining = 0
			} else {
				rows = append(rows, bytes.Clone(line))
				remaining -= len(line) + 1
			}
		}
		count++
	}
	if err := ctx.Err(); err != nil {
		return nil, 0, err
	}
	// A size refusal is not evidence of corruption in an earlier library.
	if errors.Is(scanner.Err(), bufio.ErrTooLong) {
		return nil, 0, ErrLineSize
	}
	if scanner.Err() != nil || input.N != 1 || hex.EncodeToString(digest.Sum(nil)) != o.SHA {
		return nil, 0, ErrStorage
	}
	return rows, count, nil
}
