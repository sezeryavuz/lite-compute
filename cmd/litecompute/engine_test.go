// SPDX-License-Identifier: Apache-2.0
package main

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/sezeryavuz/lite-compute/packaging"
)

func TestSQLiteBeforeLibrary(t *testing.T) {
	args, darwin, linux := os.Args, packaging.SQLiteDarwin, packaging.SQLiteLinux
	t.Cleanup(func() { os.Args, packaging.SQLiteDarwin, packaging.SQLiteLinux = args, darwin, linux })
	path := filepath.Join(t.TempDir(), "library")
	packaging.SQLiteDarwin += "UNEXPECTED\n"
	packaging.SQLiteLinux += "UNEXPECTED\n"
	for _, operation := range [][]string{
		{"serve", "--init", "--profile", "invalid", "--data", path},
		{"restore", "--data", path},
		{"migrate", "--data", path},
		{"backup", "--data", path},
		{"verify-backup", "--from", path},
		{"policy", "--data", path},
		{"controls", "--data", path},
		{"sqlite-info"},
		{"probe"},
	} {
		os.Args = append([]string{"litecompute"}, operation...)
		if e := run(); e == nil || e.Error() != "unrecognized SQLite configuration" {
			t.Fatalf("unchecked build for %s", operation[0])
		}
		if _, e := os.Lstat(path); !os.IsNotExist(e) {
			t.Fatal("unexpected side effect")
		}
	}
}
