// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"io"
	"math"
	"os"
	"path/filepath"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"golang.org/x/sys/unix"
)

// Administrative operations hold the library's exclusive lock, but
// another application can still allocate on either filesystem.
type availableBlocks struct {
	count, size int64
}

func freeBlocks(path string) availableBlocks {
	var fs unix.Statfs_t
	if unix.Statfs(path, &fs) != nil || fs.Bsize <= 0 || uint64(fs.Bavail) > math.MaxInt64/uint64(fs.Bsize) {
		return availableBlocks{}
	}
	return availableBlocks{int64(fs.Bavail), int64(fs.Bsize)}
}

// Charge each file in whole blocks. A directory full of one-byte
// measurements can require far more space than their logical byte count.
func (v availableBlocks) fits(reserve, fixed int64, files []Object) bool {
	if reserve < 0 || fixed < 0 || v.size <= 0 || v.count < 0 || v.count > math.MaxInt64/v.size {
		return false
	}
	room := v.count*v.size - controlBytes
	if room < reserve {
		return false
	}
	left := (room - reserve) / v.size
	debit := func(n int64) bool {
		if n < 0 {
			return false
		}
		if n > 0 {
			left -= 1 + (n-1)/v.size
		}
		return left >= 0
	}
	if !debit(fixed) {
		return false
	}
	for _, o := range files {
		if !debit(o.Bytes) {
			return false
		}
	}
	return true
}

func externalSpace(root string, n, reserve int64) bool {
	return freeBlocks(root).fits(reserve, n, nil)
}

// Resolve the existing parent before creating anything. Compare directory
// identities along its ancestry so a symlink or a case alias cannot turn a
// new destination into a write inside the source.
func outside(source, dest string) (string, error) {
	base, e := os.Stat(source)
	if e != nil || !base.IsDir() {
		return "", ErrStorage
	}
	dir, name := filepath.Split(strings.TrimRight(dest, string(filepath.Separator)))
	if name == "" || name == "." || name == ".." {
		return "", ErrStorage
	}
	// Evaluate links before cleaning a parent such as link/../.
	if dir == "" {
		dir = "."
	}
	resolved, e := filepath.EvalSymlinks(dir)
	if e != nil {
		return "", ErrStorage
	}
	parent, e := filepath.Abs(resolved)
	if e != nil {
		return "", ErrStorage
	}
	for dir := parent; ; dir = filepath.Dir(dir) {
		info, e := os.Stat(dir)
		if e != nil || !info.IsDir() || os.SameFile(base, info) {
			return "", ErrStorage
		}
		if dir == filepath.Dir(dir) {
			break
		}
	}
	path := filepath.Join(parent, name)
	if info, err := os.Stat(path); err == nil && os.SameFile(base, info) {
		return "", ErrStorage
	}
	return path, nil
}

// Keep the preflight allowance for journal and catalogue growth through
// commit. This is for a stopped service with an exclusive library lock.
func (s *Store) maintenanceTx(write func(*sql.Tx) error) error {
	x := s.Space()
	if s.SpaceUnsafe() {
		return ErrStorage
	}
	room := max(0, x.Available+x.SavedControl)
	return s.Tx(func(tx *sql.Tx) error {
		before, e := catalogueBytes(tx)
		if e != nil || !externalSpace(s.Root, before, s.Limits.Reserve) {
			return ErrStorage
		}
		if e = write(tx); e != nil {
			return e
		}
		after, e := catalogueBytes(tx)
		if e != nil || after-x.Catalogue > room || !externalSpace(s.Root, max(int64(0), after-before), s.Limits.Reserve) {
			return ErrStorage
		}
		return nil
	})
}

// Recheck the destination at least once per MiB and after sync. Keep
// the descriptor private and never issue a write beyond the stated size.
type recoveryWriter struct {
	file                       *os.File
	reserve, remaining, window int64
	pages                      stagedPages
}

func recoveryFile(path string, size, reserve int64) (*recoveryWriter, error) {
	if !externalSpace(filepath.Dir(path), size, reserve) {
		return nil, ErrStorage
	}
	file, e := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if e != nil {
		return nil, e
	}
	return &recoveryWriter{file: file, reserve: reserve, remaining: size}, nil
}

func (w *recoveryWriter) Write(b []byte) (int, error) {
	if int64(len(b)) > w.remaining {
		return 0, ErrStorage
	}
	done := 0
	for len(b) > 0 {
		if w.window == 0 {
			if !externalSpace(filepath.Dir(w.file.Name()), w.remaining, w.reserve) {
				return done, ErrStorage
			}
			w.window = min(MiB, w.remaining)
		}
		part := b[:min(len(b), int(w.window))]
		n, err := w.file.Write(part)
		done += n
		w.window -= int64(n)
		w.remaining -= int64(n)
		if err != nil {
			return done, err
		}
		if n != len(part) {
			return done, io.ErrShortWrite
		}
		if err = w.pages.written(w.file, n); err != nil {
			return done, err
		}
		b = b[n:]
	}
	return done, nil
}

func (w *recoveryWriter) finish() error {
	if w.remaining != 0 || w.file.Sync() != nil || !externalSpace(filepath.Dir(w.file.Name()), 0, w.reserve) {
		return ErrStorage
	}
	return w.file.Close()
}
