//go:build linux && (amd64 || arm64)

// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"errors"
	"fmt"
	"os"
	"runtime"
	"time"
	"unsafe"

	"golang.org/x/sys/unix"
)

// Go can first initialize its poller when the heap scavenger schedules a
// timer. On Linux this needs epoll_create1 and eventfd2, both deliberately
// unavailable after confinement. Register a private pipe with the runtime
// and close both ends before the filter or any request read.
func prepareTimers() error {
	r, w, err := os.Pipe()
	if err != nil {
		return err
	}
	return errors.Join(r.SetReadDeadline(time.Time{}), r.Close(), w.Close())
}

// Exact workers need only inherited pipes and file descriptors. Install the
// filter on all runtime threads before the first read of a request.
func isolate() error {
	if err := unix.Prctl(unix.PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0); err != nil {
		return err
	}
	if err := prepareTimers(); err != nil {
		return err
	}
	if err := unix.Setrlimit(unix.RLIMIT_DATA, &unix.Rlimit{Cur: 320 << 20, Max: 320 << 20}); err != nil {
		return err
	}
	arch := uint32(unix.AUDIT_ARCH_X86_64)
	if runtime.GOARCH == "arm64" {
		arch = unix.AUDIT_ARCH_AARCH64
	}
	load := func(off uint32) unix.SockFilter {
		return unix.SockFilter{Code: unix.BPF_LD | unix.BPF_W | unix.BPF_ABS, K: off}
	}
	eq := func(n uint32, yes, no uint8) unix.SockFilter {
		return unix.SockFilter{Code: unix.BPF_JMP | unix.BPF_JEQ | unix.BPF_K, K: n, Jt: yes, Jf: no}
	}
	ret := func(n uint32) unix.SockFilter { return unix.SockFilter{Code: unix.BPF_RET | unix.BPF_K, K: n} }
	allow := ret(unix.SECCOMP_RET_ALLOW)
	filter := []unix.SockFilter{load(4), eq(arch, 1, 0), ret(unix.SECCOMP_RET_KILL_PROCESS), load(0)}
	for _, nr := range []uint32{
		unix.SYS_READ, unix.SYS_WRITE, unix.SYS_CLOSE, unix.SYS_FSTAT, unix.SYS_FCNTL, unix.SYS_LSEEK,
		unix.SYS_MMAP, unix.SYS_MUNMAP, unix.SYS_MPROTECT, unix.SYS_MADVISE, unix.SYS_BRK,
		unix.SYS_FUTEX, unix.SYS_CLOCK_GETTIME, unix.SYS_NANOSLEEP, unix.SYS_SCHED_YIELD, unix.SYS_SCHED_GETAFFINITY,
		unix.SYS_GETPID, unix.SYS_GETTID, unix.SYS_GETRANDOM, unix.SYS_SIGALTSTACK, unix.SYS_TGKILL,
		unix.SYS_RT_SIGPROCMASK, unix.SYS_RT_SIGRETURN, unix.SYS_RT_SIGACTION, unix.SYS_EPOLL_PWAIT,
		unix.SYS_EPOLL_CTL, unix.SYS_EXIT, unix.SYS_EXIT_GROUP,
	} {
		filter = append(filter, eq(nr, 0, 1), allow)
	}
	// Go may need a runtime thread. Require CLONE_THREAD.
	filter = append(filter, eq(unix.SYS_CLONE, 0, 3), load(16), unix.SockFilter{Code: unix.BPF_JMP | unix.BPF_JSET | unix.BPF_K, K: unix.CLONE_THREAD, Jf: 1}, allow, ret(unix.SECCOMP_RET_ERRNO|uint32(unix.EPERM)))
	p := unix.SockFprog{Len: uint16(len(filter)), Filter: &filter[0]}
	r, _, errno := unix.Syscall(unix.SYS_SECCOMP, unix.SECCOMP_SET_MODE_FILTER, unix.SECCOMP_FILTER_FLAG_TSYNC, uintptr(unsafe.Pointer(&p)))
	runtime.KeepAlive(filter)
	if r != 0 || errno != 0 {
		return errors.New("seccomp")
	}
	if f, e := os.Open("/etc/passwd"); e == nil {
		f.Close()
		return errors.New("read")
	}
	if fd, e := unix.Socket(unix.AF_INET, unix.SOCK_STREAM, 0); e == nil {
		unix.Close(fd)
		return errors.New("network")
	}
	return nil
}
func rss(pid int) int64 {
	b, e := os.ReadFile(fmt.Sprintf("/proc/%d/statm", pid))
	if e != nil {
		return 0
	}
	var pages, r int64
	fmt.Sscan(string(b), &pages, &r)
	return r * int64(os.Getpagesize())
}
