// SPDX-License-Identifier: Apache-2.0
package main

import (
	"net/netip"
	"os"
	"regexp"
	"runtime"
	"slices"
	"strconv"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

var dnsLabel = regexp.MustCompile("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
var libraryPattern = regexp.MustCompile("^[A-Z2-7]{26}$")

func hostedSettings(host, verifier, library, gateway string) bool {
	if len(host) > 253 || !strings.Contains(host, ".") || len(verifier) != 64 || strings.Trim(verifier, "0123456789abcdef") != "" ||
		strings.Trim(verifier, "0") == "" || !libraryPattern.MatchString(library) {
		return false
	}
	for _, label := range strings.Split(host, ".") {
		if !dnsLabel.MatchString(label) {
			return false
		}
	}
	peer, e := netip.ParseAddr(gateway)
	return e == nil && peer.Zone() == "" && (peer.IsLoopback() || peer.IsPrivate())
}

func validMount(info string) bool {
	volume, readOnly := false, false
	for _, line := range strings.Split(info, "\n") {
		f := strings.Fields(line)
		if len(f) < 10 {
			continue
		}
		flags := strings.Split(f[5], ",")
		if f[4] == "/" {
			readOnly = slices.Contains(flags, "ro")
		}
		if strings.HasPrefix(f[4], "/data/") {
			return false
		}
		if f[4] != "/data" {
			continue
		}
		sep := slices.Index(f, "-")
		if sep < 6 || len(f) <= sep+2 || !slices.Contains(flags, "rw") || !slices.Contains([]string{"ext4", "xfs", "btrfs", "zfs"}, f[sep+1]) || volume {
			return false
		}
		volume = true
	}
	return volume && readOnly
}

func budgets(mem, pids, cpu string) bool {
	m, e := strconv.ParseInt(strings.TrimSpace(mem), 10, 64)
	if e != nil || m > 1024*MiB || m < 512*MiB {
		return false
	}
	n, e := strconv.Atoi(strings.TrimSpace(pids))
	if e != nil || n > 128 || n < 24 {
		return false
	}
	fields := strings.Fields(cpu)
	if len(fields) != 2 {
		return false
	}
	q, e := strconv.Atoi(fields[0])
	period, p := strconv.Atoi(fields[1])
	return e == nil && p == nil && q > 0 && q <= period
}
func hostedRuntime() bool {
	read := func(path string) string {
		b, e := os.ReadFile(path)
		if e != nil {
			return ""
		}
		return string(b)
	}
	const cg = "/sys/fs/cgroup/"
	return runtime.GOOS == "linux" && os.Geteuid() != 0 && validMount(read("/proc/self/mountinfo")) &&
		strings.Contains(read("/proc/self/status"), "NoNewPrivs:\t1\n") && budgets(read(cg+"memory.max"), read(cg+"pids.max"), read(cg+"cpu.max"))
}
