// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestWorkspaceLimits(t *testing.T) {
	root := t.TempDir()
	l := Profiles["small"]
	l.Scratch = 2 * MiB
	verify := func(want string) {
		t.Helper()
		if got := workspaceFault(root, l); got != want {
			t.Fatalf("want %q, got %q", want, got)
		}
	}
	verify("")
	file := filepath.Join(root, "detail")
	if os.WriteFile(file, []byte("x"), 0600) != nil || os.Truncate(file, l.Scratch) != nil {
		t.Fatal("fixture")
	}
	if got := Allocated(root); got < 0 || got > l.Scratch {
		t.Fatal("invalid physical allocation", got)
	}
	verify("")
	l.Scratch--
	verify("RESOURCE_LIMIT")
	l.Scratch++
	l.Reserve = 1 << 61
	verify("DISK_RESERVE")
	if os.Symlink(file, filepath.Join(root, "alias")) != nil {
		t.Fatal("fixture")
	}
	verify("SCRATCH")
	if Allocated(root) != 0 {
		t.Fatal("credited unverified bytes")
	}
	if workspaceFault(filepath.Join(root, "missing"), l) != "SCRATCH" || workspaceFault(file, l) != "SCRATCH" {
		t.Fatal("missing scratch")
	}
}
