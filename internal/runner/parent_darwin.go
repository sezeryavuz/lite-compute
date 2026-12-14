//go:build darwin && cgo

// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"os"
	"os/exec"
	"strconv"

	"golang.org/x/sys/unix"
)

// The only writer stays in the coordinator. Close-on-exec prevents
// another concurrent child from accidentally keeping it alive.
func supervise(cmd *exec.Cmd) (func(), error) {
	reader, writer, e := os.Pipe()
	if e != nil {
		return nil, e
	}
	cmd.Env = append(cmd.Env, "LC_SUPERVISOR="+strconv.Itoa(os.Getpid()), "LC_PARENT_FD="+strconv.Itoa(3+len(cmd.ExtraFiles)))
	cmd.ExtraFiles = append(cmd.ExtraFiles, reader)
	return func() { reader.Close(); writer.Close() }, nil
}

func attached() bool {
	fd, e := strconv.Atoi(os.Getenv("LC_PARENT_FD"))
	if e != nil || (fd != 3 && fd != 5) || os.Getenv("LC_SUPERVISOR") != strconv.Itoa(os.Getppid()) {
		return false
	}
	var info unix.Stat_t
	if unix.Fstat(fd, &info) != nil || info.Mode&unix.S_IFMT != unix.S_IFIFO {
		return false
	}
	unix.CloseOnExec(fd)
	if count, err := unix.Poll([]unix.PollFd{{Fd: int32(fd), Events: unix.POLLIN}}, 0); err != nil || count != 0 {
		return false
	}
	go func() {
		var b [1]byte
		for {
			if _, err := unix.Read(fd, b[:]); err != unix.EINTR {
				os.Exit(76)
			}
		}
	}()
	return true
}
