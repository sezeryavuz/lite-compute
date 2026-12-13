// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/workers"
)

func TestWorkerContract(t *testing.T) {
	q := Request{Action: "stats", Limits: Profiles["small"]}
	h := Sum(nil)
	r := &Result{Counts: Counts{Total: 5, Selected: 4, Used: 4}, Hashes: map[string]string{"used": h, "selected": h, "core": h}, Estimates: Map{"n": 4}}
	if !validOutput(q, Output{Result: r}) {
		t.Fatal("valid result refused")
	}
	for _, o := range []Output{{}, {Error: &Fault{Code: "query?secret"}}, {Table: &Table{}, Result: r},
		{Result: &Result{Counts: Counts{Total: 3, Selected: 2, Used: 3}, Hashes: r.Hashes, Estimates: r.Estimates}},
		{Result: &Result{Counts: r.Counts, Hashes: r.Hashes, Estimates: r.Estimates, Diagnostics: []Map{{"record": 6.0}}}}} {
		if validOutput(q, o) {
			t.Fatal("accepted malformed output")
		}
	}
	r.Hashes["used"] = "bogus"
	if validOutput(q, Output{Result: r}) {
		t.Fatal("invalid digest")
	}
	var result Output
	if Decode([]byte(`{"result":{"estimates":{"n":1e10000}}}`), &result) == nil {
		t.Fatal("nonfinite accepted")
	}
}
func TestWorkerIntegrity(t *testing.T) {
	dir := t.TempDir()
	dest := filepath.Join(dir, "workers")
	if os.Mkdir(dest, 0700) != nil {
		t.Fatal("mkdir")
	}
	files, e := workers.Files.ReadDir(".")
	if e != nil {
		t.Fatal(e)
	}
	for _, f := range files {
		b, e := workers.Files.ReadFile(f.Name())
		if e != nil {
			t.Fatal(e)
		}
		if os.WriteFile(filepath.Join(dest, f.Name()), b, 0600) != nil {
			t.Fatal("copy")
		}
	}
	eng := Engine{Runtime: dir}
	if _, e := eng.verifyWorkers(); e != nil {
		t.Fatal(e)
	}
	if os.WriteFile(filepath.Join(dest, "guard.py"), nil, 0600) != nil {
		t.Fatal("truncate")
	}
	if _, e := eng.verifyWorkers(); e == nil {
		t.Fatal("changed worker accepted")
	}
	if e := os.Symlink("../outside", filepath.Join(dest, "unsafe")); e != nil {
		t.Fatal(e)
	}
	if _, e := tree(dest); e == nil {
		t.Fatal("path escape")
	}
}
