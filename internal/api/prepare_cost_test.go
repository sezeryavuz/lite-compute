// SPDX-License-Identifier: Apache-2.0
package api

import (
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func costTable(rows, width int) Table {
	return Table{Rows: rows, Schema: Schema{Columns: make([]Column, width)}, Quality: Map{"decoded": float64(rows * width * 4)}}
}

func TestTransformBudget(t *testing.T) {
	sort := Map{"op": "sort", "keys": []any{"a"}}
	one := func(cost float64) graph {
		v := Version{ID: "source", Transform: Map{"steps": []any{sort}}}
		v.Table.Quality = Map{"evaluations": cost}
		return graph{{Version: v}}
	}
	for _, test := range []struct {
		prior float64
		code  string
	}{
		{999_999_999, ""}, {1e9, "EVALUATION_LIMIT"}, {1e9 + 1, "EVALUATION_LIMIT"}, {0, "CORRUPT"}, {0.5, "CORRUPT"},
	} {
		g := one(test.prior)
		var b prepareCost
		err := b.inherit(g, g)
		if err == nil {
			err = b.propose(Profiles["small"], costTable(1, 2), Table{}, []Map{sort}, 100)
		}
		if test.code == "" {
			if err != nil || b.Upstream != 999_999_999 || b.Evaluations != 1_000_000_000 || b.Steps != 2 {
				t.Errorf("boundary or shared ancestor charged twice: %+v %v", b, err)
			}
		} else if err == nil || err.Code != test.code {
			t.Errorf("prior %v: got %v", test.prior, err)
		}
	}
}

func TestPrepareIntermediateCosts(t *testing.T) {
	limits := Profiles["small"]
	long := Map{"op": "long", "columns": []any{"a", "b"}}
	reduce := Map{"op": "group", "keys": []any{}, "aggregates": []any{Map{"fn": "count"}}}
	var b prepareCost
	if e := b.propose(limits, costTable(250000, 4), Table{}, []Map{long, reduce}, 1024); e != nil {
		t.Fatal(e)
	}
	if b.Evaluations != 1_000_000 || b.RowsWritten != 500001 || b.PeakRows != 500000 || b.PeakColumns != 4 || b.ScratchBytes != 512*MiB || b.SavedBytes < 4*MiB {
		t.Fatalf("%+v", b)
	}
	for _, c := range []struct {
		rows, cols int
		step       Map
		want       string
	}{
		{250001, 2, long, "ROWS"},
		{166667, 3, Map{"op": "long", "columns": []any{"a", "b", "c"}}, "ROWS"},
		{10, 128, Map{"op": "long", "columns": []any{"a"}}, "COLUMNS"},
		{10, 2, Map{"op": "wide", "keys": []any{"a"}, "levels": make([]any, 129)}, "PIVOT_LIMIT"},
		{1, 1, Map{"op": "join", "keys": Map{"x": "a"}}, "JOIN_INPUT"},
		{1, 2, Map{"op": "project", "columns": "x"}, "RECIPE"},
		{1, 2, Map{"op": "sql"}, "TRANSFORM"},
	} {
		var p prepareCost
		if e := p.propose(limits, costTable(c.rows, c.cols), Table{}, []Map{c.step, reduce}, 1); e == nil || e.Code != c.want {
			t.Errorf("expected %s, got %v", c.want, e)
		}
	}
}

func TestWorkAcrossBranches(t *testing.T) {
	var b prepareCost
	for i := range 2 {
		branch := Version{ID: []string{"one", "two"}[i], Table: costTable(2, 3), Transform: Map{"steps": []any{Map{"op": "join"}}}}
		branch.Table.Quality["evaluations"] = float64(6)
		if e := b.inherit(graph{{Version: branch}}); e != nil {
			t.Fatal(e)
		}
	}
	join := Map{"op": "join", "keys": Map{"a": "b"}, "cardinality": "m:1", "how": "left"}
	if e := b.propose(Profiles["small"], costTable(2, 2), costTable(2, 2), []Map{join}, 20); e == nil || e.Code != "STEP_LIMIT" {
		t.Fatalf("third join %v", e)
	}
}
