// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"syscall"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"golang.org/x/sys/unix"
)

// A sparse file's holes still count against scratch, but cannot be
// subtracted from a projection of future physical writes. Only credit
// blocks we could actually count, up to the file's logical length.
func usage(root string) (logical, allocated int64, err error) {
	err = filepath.WalkDir(root, func(path string, d os.DirEntry, e error) error {
		if e == nil && d.IsDir() {
			return nil
		}
		var info fs.FileInfo
		if e == nil {
			info, e = d.Info()
		}
		// A spill file may be reclaimed while enumerating a live job.
		if path != root && errors.Is(e, os.ErrNotExist) {
			return nil
		}
		if e != nil {
			return e
		}
		if !info.Mode().IsRegular() || info.Size() < 0 || logical > (1<<62)-info.Size() {
			return fs.ErrInvalid
		}
		logical += info.Size()
		if stat, ok := info.Sys().(*syscall.Stat_t); ok && stat.Blocks > 0 && stat.Blocks < 1<<53 && stat.Nlink == 1 {
			allocated += min(stat.Blocks*512, info.Size())
		}
		return nil
	})
	return
}

func Allocated(path string) int64 {
	_, allocated, err := usage(path)
	if err != nil {
		return 0
	}
	return allocated
}

// Check during execution and at process exit. A worker finishing between
// timer ticks cannot turn an over-limit output into a published result.
func workspaceFault(dir string, l Limits) string {
	if dir == "" {
		return ""
	} // the exact worker's empty-input isolation probe
	info, err := os.Lstat(dir)
	if err != nil || !info.IsDir() {
		return "SCRATCH"
	}
	n, _, err := usage(dir)
	if err != nil {
		return "SCRATCH"
	}
	if n > l.Scratch {
		return "RESOURCE_LIMIT"
	}
	var fs unix.Statfs_t
	if unix.Statfs(dir, &fs) != nil || int64(fs.Bavail)*int64(fs.Bsize) < l.Reserve+8*MiB {
		return "DISK_RESERVE"
	}
	return ""
}
