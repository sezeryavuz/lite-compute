// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"os"
	"runtime"

	"golang.org/x/sys/unix"
)

// Only the private, newly created staging file is eligible. After writing
// a full window, request write-back of those pages and let the kernel
// reuse them during the next window. The final file and directory syncs
// in Store.save are still required before the object can be referenced.
const stageWindow int64 = 32 << 20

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
