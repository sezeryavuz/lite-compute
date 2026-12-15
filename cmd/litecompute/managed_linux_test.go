// SPDX-License-Identifier: Apache-2.0
package main

import (
	"strings"
	"testing"
)

func TestManagedMount(t *testing.T) {
	root := "1 0 0:1 / / rw - overlay overlay rw\n"
	data := "2 1 1:2 / /data rw,relatime - ext4 /dev/test rw\n"
	if !managedMount(root+data) || validMount(root+data) {
		t.Fatal("wrong profile")
	}
	for _, bad := range []string{"", strings.Replace(data, "ext4", "tmpfs", 1), strings.Replace(data, "rw,", "ro,", 1), data + data, data + strings.Replace(data, "/data", "/data/other", 1), data + strings.Replace(data, "/data", "/app", 1)} {
		if managedMount(root + bad) {
			t.Fatal("unsafe mount accepted")
		}
	}
	if managedBoundary(false) {
		t.Fatal("bypassed launch restrictions")
	}
}
