// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"runtime/debug"
	"strings"
	"testing"
)

func TestSQLiteInventory(t *testing.T) {
	b, e := VerifySQLite()
	if e != nil {
		t.Fatal(e)
	}
	if len(b.Options) != 57 || b.Version != "3.54.1" {
		t.Fatal("unexpected SQLite inventory")
	}
	for _, changed := range []string{strings.Replace(b.Text(), b.Version, "0.0.0", 1), strings.Replace(b.Text(), b.Source, "unverified", 1), strings.Replace(b.Text(), "THREADSAFE=1", "THREADSAFE=0", 1), b.Text() + "EXTRA\n"} {
		if _, e := checkSQLite(changed); e == nil {
			t.Fatal("accepted a different SQLite build")
		}
	}
	dep := debug.Module{Path: sqliteDriver, Version: sqliteModule, Sum: sqliteChecksum}
	if !matchesDriver([]*debug.Module{&dep}) {
		t.Fatal("driver not found")
	}
	for _, alter := range []func(*debug.Module){
		func(d *debug.Module) { d.Path = "" }, func(d *debug.Module) { d.Sum = "other" }, func(d *debug.Module) { d.Version = "v1.64.1" }, func(d *debug.Module) { d.Replace = &dep },
	} {
		changed := dep
		alter(&changed)
		if matchesDriver([]*debug.Module{&changed}) {
			t.Fatal("accepted a different driver")
		}
	}
}
