//go:build linux && (amd64 || arm64)

// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"os"
	"os/exec"
	"runtime"
	"strconv"
	"syscall"
	"unsafe"

	"golang.org/x/sys/unix"
)

// On Linux the kernel watches the creating thread. Keep that thread
// attached until the child has been reaped, including cancellation.
func supervise(cmd *exec.Cmd) (func(), error) {
	cmd.Env = append(cmd.Env, "LC_SUPERVISOR="+strconv.Itoa(os.Getpid()))
	cmd.SysProcAttr = &syscall.SysProcAttr{Pdeathsig: syscall.SIGKILL}
	runtime.LockOSThread()
	return runtime.UnlockOSThread, nil
}
func attached() bool {
	var death int32
	_, _, err := unix.Syscall6(unix.SYS_PRCTL, unix.PR_GET_PDEATHSIG, uintptr(unsafe.Pointer(&death)), 0, 0, 0, 0)
	return err == 0 && death == int32(unix.SIGKILL) && os.Getenv("LC_SUPERVISOR") == strconv.Itoa(os.Getppid())
}
