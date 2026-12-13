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
	for _, o := range []Output{{}, {Error: &Fault{Code: "query?secret"}}, {Error: &Fault{Code: "CSV", Records: []int{0}}}, {Table: &Table{}, Result: r},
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

func TestObservationReply(t *testing.T) {
	q := Request{Action: "records", Limits: Profiles["small"], Schema: Schema{Columns: []Column{{Type: "int64"}}}, Window: &Window{Total: 3, Limit: 1, Inputs: []int{2, 4}, Linked: true}}
	row := Observation{Values: []any{"100"}, Ordinal: 1, Left: []int{1, 2}, Right: []int{3}}
	valid := func(r Observation) bool { return validOutput(q, Output{Records: &Records{Items: []Observation{r}}}) }
	if !valid(row) {
		t.Fatal("rejected valid row")
	}
	for i, edit := range []func(*Observation){
		func(r *Observation) { r.Left = []int{3} },
		func(r *Observation) { r.Left = []int{1, 1} },
		func(r *Observation) { r.Right = []int{0} },
		func(r *Observation) { r.Ordinal = 2 },
		func(r *Observation) { r.Values = []any{1.0} },
		func(r *Observation) { r.Values = []any{"100.0"} },
		func(r *Observation) { r.Values = []any{"9223372036854775808"} },
		func(r *Observation) { r.Clipped = []int{2} },
		func(r *Observation) { r.Clipped = []int{1} },
		func(r *Observation) { r.Span = []int{1, 2} },
		func(r *Observation) { r.Groups = []Membership{{Step: 0}} },
	} {
		test := row
		edit(&test)
		if valid(test) {
			t.Fatalf("bad reply %d", i)
		}
	}
}

func TestPartitions(t *testing.T) {
	const limit = 8 << 20
	for _, tc := range []struct {
		rows        int
		split, n, m float64
		want        bool
	}{
		{8193, 8192, 8192, 1, true},
		{9, 8, limit, 5, true},
		{4097, 4095, limit - 2048, 2054, true},
		{4097, 4095, limit - 2048, 2048, false},
		{8194, 8193, 8193, 1, false},
		{9, 8, limit + 1, 5, false},
		{9, 8, limit, 0, false},
		{9, 8.5, limit, 5, false},
		{9, 9, limit, 5, false},
	} {
		tab := Table{Rows: tc.rows, Quality: Map{"decoded": tc.n + tc.m, "chunks": 2.0,
			"partitionEnds": []any{tc.split, float64(tc.rows)}, "partitionBytes": []any{tc.n, tc.m}}}
		if validPartitions(&tab, Profiles["small"]) != tc.want {
			t.Errorf("wrong classification %+v", tc)
		}
		tab.Quality["decoded"] = []any{1}
		if validPartitions(&tab, Profiles["small"]) {
			t.Fatal("bad total")
		}
	}
}
