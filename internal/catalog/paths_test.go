// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/unix"
)

func TestPrivatePaths(t *testing.T) {
	for _, name := range []string{"lock", "catalog.sqlite", "catalog.sqlite-journal", "object", "objects", "scratch", "staging", "cache", "diagnostics", "catalog.sqlite-wal", "catalog.sqlite-shm", "lock-fifo"} {
		t.Run(name, func(t *testing.T) {
			s := openTest(t)
			_, _, original := saveFixture(t, s, "private example")
			path := filepath.Join(s.Root, name)
			peer := filepath.Join(filepath.Dir(s.Root), "alias")
			s.Close()
			switch name {
			case "catalog.sqlite-wal", "catalog.sqlite-shm":
				require(t, os.WriteFile(path, nil, 0600))
			case "lock-fifo":
				path = filepath.Join(s.Root, "lock")
				require(t, os.Remove(path))
				require(t, unix.Mkfifo(path, 0600))
			case "objects", "scratch", "staging", "cache", "diagnostics":
				require(t, os.Rename(path, peer))
				require(t, os.Symlink(peer, path))
			default:
				if name == "object" {
					path = s.Path(original)
				}
				if name == "catalog.sqlite-journal" {
					require(t, os.WriteFile(path, nil, 0600))
				}
				require(t, os.Link(path, peer))
			}
			if other, e := Open(s.Root, "", false); e == nil {
				other.Close()
				t.Fatal("accepted ambiguous file binding")
			}
			if _, e := os.Lstat(path); e != nil {
				t.Fatal("unexpected file removal")
			}
		})
	}
}
