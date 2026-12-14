// SPDX-License-Identifier: Apache-2.0
package api

import (
	"slices"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestSharedLabelsAcrossBranches(t *testing.T) {
	raw := func(cols ...string) node {
		n := node{}
		for _, id := range cols {
			n.Table.Schema.Columns = append(n.Table.Schema.Columns, Column{ID: id, Unit: "mixed", Type: "decimal"})
		}
		return n
	}
	stage := func(parents []int, steps ...any) node {
		return node{Version: Version{Transform: Map{"steps": steps}}, parents: parents}
	}
	scale := func(name, label string, keep bool) Map {
		m := Map{"op": "convert", "column": name, "unitColumn": label, "to": "m", "scale": 3}
		if keep {
			m["keepUnitLabels"] = true
		}
		return m
	}
	project := func(ids ...any) Map { return Map{"op": "project", "columns": ids} }
	makeMixed := func(s string) Map { return Map{"op": "cast", "column": s, "unit": "mixed"} }
	pair := raw("a", "b")
	a, b := scale("a", "s", false), scale("b", "s", false)
	retain := scale("a", "s", true)
	left, both := []int{0}, []int{0, 1}
	join := Map{"op": "join", "prefix": "r_", "keys": Map{"k": "key"}}
	stack := Map{"op": "long", "columns": []any{"a", "b"}, "variable": "label", "value": "v"}
	spread := Map{"op": "wide", "keys": []any{"s"}, "variable": "label", "value": "v", "levels": []any{"a", "b"}}
	for _, tt := range []struct {
		name string
		g    graph
		held bool
	}{
		{"raw", graph{pair}, false},
		{"one", graph{raw("a"), stage(left, a)}, false},
		{"both retained", graph{pair, stage(left, retain, scale("b", "s", true))}, false},
		{"last replaced", graph{pair, stage(left, retain, b)}, false},
		{"project first", graph{pair, stage(left, project("b", "s"), b)}, false},
		{"project later", graph{pair, stage(left, a, project("a"))}, true},
		{"first", graph{pair, stage(left, a)}, true},
		{"both", graph{pair, stage(left, b, a)}, true},
		{"descendant", graph{pair, stage(left, retain), stage([]int{1}, b)}, false},
		{"saved prior", graph{pair, stage(left, a), stage([]int{1}, b)}, true},
		{"second cast", graph{raw("a"), stage(left, a, makeMixed("b"), b)}, true},
		{"second cast with separate label", graph{raw("a"), stage(left, a, makeMixed("b"), scale("b", "s2", false))}, false},
		{"new mixed", graph{raw("a"), stage(left, makeMixed("b"), a)}, true},
		{"copy", graph{raw("a"), stage(left, a, Map{"op": "derive", "id": "other", "expr": Map{"column": "s"}}, makeMixed("b"), scale("b", "other", true))}, true},
		{"loaded lookup", graph{raw("a"), raw("b"), stage(both, join, a)}, true},
		{"safe lookup", graph{raw("a"), raw("b"), stage(both, join, retain, scale("r_b", "r_s", false))}, false},
		{"lookup label", graph{raw("a"), raw("b"), stage([]int{1}, b), stage([]int{0, 2}, join, scale("a", "r_s", true))}, true},
		{"long", graph{pair, stage(left, stack, scale("v", "s", false))}, false},
		{"wide", graph{pair, stage(left, stack, spread, a)}, true},
		{"group", graph{raw("a"), stage(left, a, Map{"op": "group", "keys": []any{"s"}}, makeMixed("b"), b)}, true},
		{"sibling order", graph{pair, stage(left, retain), stage(left, b)}, true},
	} {
		t.Run(tt.name, func(t *testing.T) {
			original := Digest(tt.g)
			for _, g := range []graph{tt.g, slices.Clone(tt.g)} {
				f := g.checkLabels()
				if (f != nil) != tt.held || f != nil && f.Code != "UNIT_REVIEW" || Digest(g) != original {
					t.Fatal("changed or inconsistent decision", f)
				}
			}
		})
	}
}
