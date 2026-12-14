// SPDX-License-Identifier: Apache-2.0
package main

import (
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestHostedPolicy(t *testing.T) {
	check := func(host, gateway string) bool { return hostedSettings(host, Sum([]byte(ID())), ID(), gateway) }
	if !check("service.example.test", "127.0.0.1") || check("*.test", "127.0.0.1") || check("bad.test:8761", "127.0.0.1") || check("private.test", "0.0.0.0") {
		t.Fatal("host boundary")
	}
	info := "1 0 0:0 / / ro,nosuid - overlay overlay ro\n2 1 1:0 /profile /data rw,nosuid - ext4 /dev/sdb rw"
	if !validMount(info) || validMount(strings.Replace(info, "ext4", "tmpfs", 1)) || validMount(strings.Replace(info, "/data", "/wrong", 1)) || validMount(strings.Replace(info, "ro,", "rw,", 1)) {
		t.Fatal("mount")
	}
	if !budgets("1073741824", "72", "100000 100000") || budgets("max", "72", "100000 100000") || budgets("1073741825", "72", "100000 100000") || budgets("1073741824", "max", "100000 100000") || budgets("1073741824", "72", "100001 100000") {
		t.Fatal("cgroup")
	}
}
