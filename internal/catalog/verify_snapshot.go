// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"os"
	"path/filepath"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/migrations"
)

func validID(id string) bool {
	return len(id) == 26 && strings.Trim(id, "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") == ""
}

// Inspect only a fixed-format snapshot. Never execute SQL from the source,
// follow symbolic links, infer trust from an adjacent checksum or restore in
// place. An authenticated index is a prerequisite, even for a dry run.
func inspectSnapshot(folder, checksum string) (Snapshot, int64, error) {
	var m Snapshot
	bad := func() (Snapshot, int64, error) { return Snapshot{}, 0, ErrStorage }
	for _, p := range []string{folder, filepath.Join(folder, "objects")} {
		info, e := os.Lstat(p)
		if e != nil || !info.IsDir() {
			return bad()
		}
	}
	contents, e := os.ReadDir(folder)
	if e != nil || len(contents) != 3 {
		return bad()
	}
	if readTrusted(filepath.Join(folder, "index.json"), checksum, &m) != nil || m.Format != "litecompute-backup@1" || m.Schema != Sum([]byte(migrations.Initial)) || !validID(m.Library) || !validPolicy(m.Limits) || m.Catalogue.ID != "catalog.sqlite" || m.Catalogue.Bytes <= 0 || m.Catalogue.Bytes > 1<<40 || m.Time <= 0 || m.Time > Now()+60 {
		return bad()
	}
	// Require exactly the listed objects. Check the count before joining names
	// and reject duplicates even if the trusted index was incorrectly generated.
	objects, e := os.ReadDir(filepath.Join(folder, "objects"))
	if e != nil || len(objects) != len(m.Objects) {
		return bad()
	}
	total := m.Catalogue.Bytes
	seen := map[string]bool{}
	for _, o := range m.Objects {
		if !validID(o.ID) || seen[o.ID] || o.Bytes < 0 || o.Bytes > 64<<30 || o.Bytes > 1<<40-total || len(o.SHA) != 64 || strings.Trim(o.SHA, "0123456789abcdef") != "" {
			return bad()
		}
		total += o.Bytes
		seen[o.ID] = true
	}
	for _, file := range objects {
		if !seen[file.Name()] || !file.Type().IsRegular() {
			return bad()
		}
	}
	return m, total, nil
}

// VerifySnapshot checks every file without opening the saved database.
// Restoration also repeats all byte checks while copying into a fresh root.
func VerifySnapshot(folder, checksum string) (int64, error) {
	m, total, e := inspectSnapshot(folder, checksum)
	if e != nil {
		return 0, e
	}
	check := func(path string, o Object) bool {
		info, e := os.Lstat(path)
		if e != nil || !info.Mode().IsRegular() || info.Size() != o.Bytes {
			return false
		}
		f, e := os.Open(path)
		if e != nil {
			return false
		}
		defer f.Close()
		sum, size, e := Hash(f)
		return e == nil && size == o.Bytes && sum == o.SHA
	}
	if !check(filepath.Join(folder, "catalog.sqlite"), m.Catalogue) {
		return 0, ErrStorage
	}
	for _, o := range m.Objects {
		if !check(filepath.Join(folder, "objects", o.ID), o) {
			return 0, ErrStorage
		}
	}
	return total, nil
}
