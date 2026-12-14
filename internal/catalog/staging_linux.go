// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"os"
	"runtime"

	"golang.org/x/sys/unix"
)

// Use only with new private staging or maintenance files. After writing
// a full window, request write-back of those pages and let the kernel
// reuse them during the next window. The final file and directory syncs
// are still required before the object can be referenced.
const stageWindow int64 = 32 << 20

// A full validation leaves the raw file cached even though subsequent
// analysis reads the typed table. Offer the clean pages back before
// joins and sorts compete with them. This is never an admission credit.
func releaseSourcePages(f *os.File, size int64) {
	if size >= stageWindow {
		_ = unix.Fadvise(int(f.Fd()), 0, size, unix.FADV_DONTNEED)
		runtime.KeepAlive(f)
	}
}

type stagedPages struct {
	size, through int64
}

func (p *stagedPages) written(f *os.File, n int) error {
	p.size += int64(n)
	end := p.size / stageWindow * stageWindow
	if end == p.through {
		return nil
	}
	fd := int(f.Fd())
	defer runtime.KeepAlive(f)
	if unix.Fdatasync(fd) != nil {
		return ErrStorage
	}
	// The advice is optional. A filesystem may ignore or reject it.
	// No admission or integrity guarantee relies on releasing cached data.
	_ = unix.Fadvise(fd, p.through, end-p.through, unix.FADV_DONTNEED)
	p.through = end
	return nil
}
