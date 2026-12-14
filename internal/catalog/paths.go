// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"errors"
	"os"
	"path/filepath"
	"syscall"
)

// SQLite and worker files belong to one private library. Refuse a second
// directory entry for live state even when the contents currently match.
func singleFile(info os.FileInfo) bool {
	if info == nil || !info.Mode().IsRegular() {
		return false
	}
	stat, ok := info.Sys().(*syscall.Stat_t)
	return ok && stat.Nlink == 1
}

func privatePaths(root string) bool {
	for _, name := range []string{"lock", "catalog.sqlite", "catalog.sqlite-journal", "objects", "scratch", "staging", "cache", "diagnostics", "catalog.sqlite-wal", "catalog.sqlite-shm"} {
		info, e := os.Lstat(filepath.Join(root, name))
		if errors.Is(e, os.ErrNotExist) {
			continue
		}
		if e != nil {
			return false
		}
		switch name {
		case "lock", "catalog.sqlite", "catalog.sqlite-journal":
			if !singleFile(info) {
				return false
			}
		case "catalog.sqlite-wal", "catalog.sqlite-shm":
			// The service only uses a rollback journal. Do not attempt to convert
			// or discard an unfamiliar journal or shared-memory file.
			return false
		default:
			if !info.IsDir() {
				return false
			}
		}
	}
	return true
}
