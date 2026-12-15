// SPDX-License-Identifier: Apache-2.0

package main

import (
	"os"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"syscall"
	"unsafe"

	"golang.org/x/sys/unix"
)

func procText(path string) string {
	v, _ := os.ReadFile(path)
	return string(v)
}

func managedMount(info string) bool {
	valid := false
	for _, line := range strings.Split(info, "\n") {
		f := strings.Fields(line)
		if len(f) < 6 {
			continue
		}
		if strings.HasPrefix(f[4], "/data/") || f[4] == "/app" || strings.HasPrefix(f[4], "/app/") {
			return false
		}
		if f[4] != "/data" {
			continue
		}
		sep := slices.Index(f, "-")
		if valid || sep < 6 || len(f) <= sep+2 || !slices.Contains(strings.Split(f[5], ","), "rw") || !slices.Contains([]string{"ext4", "xfs", "btrfs", "zfs"}, f[sep+1]) {
			return false
		}
		valid = true
	}
	return valid
}

func privateDirectory(p string) bool {
	v, e := os.Lstat(p)
	if e != nil || !v.IsDir() || v.Mode().Perm() != 0700 {
		return false
	}
	return v.Sys().(*syscall.Stat_t).Uid == 65532
}

func managedHost(drill bool) bool {
	const cg = "/sys/fs/cgroup/"
	pids, err := strconv.Atoi(strings.TrimSpace(procText(cg + "pids.max")))
	if err != nil || pids < 24 {
		return false
	}
	if !budgets(procText(cg+"memory.max"), strconv.Itoa(min(72, pids)), procText(cg+"cpu.max")) {
		return false
	}
	status := procText("/proc/self/status")
	for _, k := range []string{"CapInh", "CapPrm", "CapEff", "CapAmb"} {
		if !strings.Contains(status, k+":\t0000000000000000\n") {
			return false
		}
	}
	if os.Getuid() != 65532 || os.Geteuid() != 65532 || os.Getgid() != 65532 || os.Getegid() != 65532 ||
		!managedMount(procText("/proc/self/mountinfo")) || !privateDirectory(managedRoot) || (drill && !privateDirectory(recoveryRoot)) {
		return false
	}
	for _, p := range []string{"/data", "/data/identity", "/app"} {
		st, e := os.Lstat(p)
		if e != nil || !st.IsDir() || st.Mode().Perm()&0022 != 0 || st.Sys().(*syscall.Stat_t).Uid != 0 {
			return false
		}
	}
	return true
}

// Apply Landlock to the launching thread, then replace the process. All
// runtime threads and workers are born confined. A fresh worker's own
// Landlock and seccomp filters can only further restrict it.
func sealManaged(drill bool) error {
	runtime.LockOSThread()
	if !managedHost(drill) || unix.Prctl(unix.PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != nil {
		return errManaged
	}
	if unix.Setrlimit(unix.RLIMIT_NPROC, &unix.Rlimit{Cur: 72, Max: 72}) != nil {
		return errManaged
	}
	const (
		execute = 1
		// REFER permits atomic renames from staging to objects. Both
		// endpoints must be inside an allowed tree.
		writes = unix.LANDLOCK_ACCESS_FS_WRITE_FILE | unix.LANDLOCK_ACCESS_FS_REMOVE_DIR |
			unix.LANDLOCK_ACCESS_FS_REMOVE_FILE | unix.LANDLOCK_ACCESS_FS_MAKE_DIR |
			unix.LANDLOCK_ACCESS_FS_MAKE_REG | unix.LANDLOCK_ACCESS_FS_REFER | unix.LANDLOCK_ACCESS_FS_TRUNCATE
		// Restrict execution, all mutations including truncate, and outbound TCP.
		handled = 0x7fff &^ (1<<2 | 1<<3)
	)
	type policy struct{ FS, Net uint64 }
	rules := policy{handled, unix.LANDLOCK_ACCESS_NET_CONNECT_TCP}
	fd, _, errno := unix.Syscall(unix.SYS_LANDLOCK_CREATE_RULESET, uintptr(unsafe.Pointer(&rules)), unsafe.Sizeof(rules), 0)
	if errno != 0 {
		return errManaged
	}
	defer unix.Close(int(fd))
	permit := func(path string, mask uint64) bool {
		f, e := unix.Open(path, unix.O_PATH|unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0)
		if e != nil {
			return false
		}
		defer unix.Close(f)
		attr := struct {
			Access uint64
			Parent int32
		}{mask, int32(f)}
		_, _, e2 := unix.Syscall6(unix.SYS_LANDLOCK_ADD_RULE, fd, unix.LANDLOCK_RULE_PATH_BENEATH, uintptr(unsafe.Pointer(&attr)), 0, 0, 0)
		return e2 == 0
	}
	if !permit(managedRoot, writes) || (drill && !permit(recoveryRoot, writes)) || !permit("/app", execute) || !permit("/lib", execute) || !permit("/lib64", execute) {
		return errManaged
	}
	if _, _, errno = unix.Syscall(unix.SYS_LANDLOCK_RESTRICT_SELF, fd, 0, 0); errno != 0 {
		return errManaged
	}
	// No network clients in this profile. Deny connection attempts and
	// datagram sends, including those that don't use connect(2).
	arch := uint32(unix.AUDIT_ARCH_X86_64)
	if runtime.GOARCH == "arm64" {
		arch = unix.AUDIT_ARCH_AARCH64
	} else if runtime.GOARCH != "amd64" {
		return errManaged
	}
	filter := []unix.SockFilter{
		{Code: unix.BPF_LD | unix.BPF_W | unix.BPF_ABS, K: 4},
		{Code: unix.BPF_JMP | unix.BPF_JEQ | unix.BPF_K, K: arch, Jt: 1},
		{Code: unix.BPF_RET | unix.BPF_K, K: unix.SECCOMP_RET_KILL_PROCESS},
		{Code: unix.BPF_LD | unix.BPF_W | unix.BPF_ABS, K: 0},
		{Code: unix.BPF_JMP | unix.BPF_JGE | unix.BPF_K, K: 1 << 30, Jf: 1},
		{Code: unix.BPF_RET | unix.BPF_K, K: unix.SECCOMP_RET_KILL_PROCESS},
	}
	for _, nr := range []uint32{unix.SYS_CONNECT, unix.SYS_SENDTO, unix.SYS_SENDMSG, unix.SYS_SENDMMSG, unix.SYS_IO_URING_SETUP, unix.SYS_IO_URING_ENTER, unix.SYS_IO_URING_REGISTER, unix.SYS_FCHMOD, unix.SYS_FCHMODAT, unix.SYS_FCHMODAT2, unix.SYS_FCHOWN, unix.SYS_FCHOWNAT, unix.SYS_SETXATTR, unix.SYS_LSETXATTR, unix.SYS_FSETXATTR, unix.SYS_REMOVEXATTR, unix.SYS_LREMOVEXATTR, unix.SYS_FREMOVEXATTR} {
		filter = append(filter, unix.SockFilter{Code: unix.BPF_JMP | unix.BPF_JEQ | unix.BPF_K, K: nr, Jf: 1}, unix.SockFilter{Code: unix.BPF_RET | unix.BPF_K, K: unix.SECCOMP_RET_ERRNO | uint32(unix.EPERM)})
	}
	if runtime.GOARCH == "amd64" {
		// Older path-based chmod/chown operations (absent on arm64).
		for _, nr := range []uint32{90, 92, 94} {
			filter = append(filter, unix.SockFilter{Code: unix.BPF_JMP | unix.BPF_JEQ | unix.BPF_K, K: nr, Jf: 1}, unix.SockFilter{Code: unix.BPF_RET | unix.BPF_K, K: unix.SECCOMP_RET_ERRNO | uint32(unix.EPERM)})
		}
	}
	filter = append(filter, unix.SockFilter{Code: unix.BPF_RET | unix.BPF_K, K: unix.SECCOMP_RET_ALLOW})
	prog := unix.SockFprog{Len: uint16(len(filter)), Filter: &filter[0]}
	if _, _, errno = unix.Syscall(unix.SYS_SECCOMP, unix.SECCOMP_SET_MODE_FILTER, 0, uintptr(unsafe.Pointer(&prog))); errno != 0 {
		return errManaged
	}
	env := []string{"GOMAXPROCS=1", "GOTRACEBACK=none", "LANG=C", "TZ=UTC", "TMPDIR=" + managedRoot + "/scratch"}
	for _, key := range []string{"PORT", "LC_LIBRARY_ID", "LC_HOST", "LC_CLIENT_CERT", "LC_OWNER_BOX", "LC_PUBLIC_PORT"} {
		env = append(env, key+"="+os.Getenv(key))
	}
	args := []string{"/app/litecompute", "managed-child"}
	if drill {
		args = append(args, "check-restore")
	}
	return syscall.Exec(args[0], args, env)
}

func managedBoundary(drill bool) bool {
	var limit unix.Rlimit
	if !managedHost(drill) || !strings.Contains(procText("/proc/self/status"), "NoNewPrivs:\t1\n") ||
		unix.Getrlimit(unix.RLIMIT_NPROC, &limit) != nil || limit.Max != 72 || limit.Cur != 72 {
		return false
	}
	// An argument alone never enables managed operation. Test the actual
	// write policy on the image's otherwise world-writable temporary directory
	// and the connection filter without opening a network connection.
	st, e := os.Lstat("/tmp")
	if e != nil || !st.IsDir() || st.Mode().Perm() != 0777 {
		return false
	}
	f, e := os.CreateTemp("/tmp", "boundary-")
	if e == nil {
		f.Close()
		os.Remove(f.Name())
		return false
	}
	_, _, errno := unix.Syscall(unix.SYS_CONNECT, ^uintptr(0), 0, 0)
	return os.IsPermission(e) && errno == unix.EPERM
}
