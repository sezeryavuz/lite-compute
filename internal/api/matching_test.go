// SPDX-License-Identifier: Apache-2.0
package api

import (
	"maps"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestRoundedKeyHistory(t *testing.T) {
	stage := func(input []int, steps ...any) node {
		return node{Version: Version{Transform: Map{"steps": steps}}, parents: input}
	}
	raw := node{}
	raw.Table.Schema.Columns = []Column{{ID: "s", Type: "id"}, {ID: "a", Type: "float64", Unit: "s"}}
	left, both := []int{0}, []int{0, 1}
	lookup := func(x, y string) Map {
		return Map{"op": "join", "keys": Map{x: y}, "prefix": "r_", "keyRule": joinRule}
	}
	spread := func(k string) Map {
		return Map{"op": "wide", "keys": []any{k}, "variable": "name", "value": "v", "levels": []any{"x", "y"}, "keyRule": pivotRule}
	}
	old := spread("s")
	delete(old, "keyRule")
	project := Map{"op": "project", "columns": []any{"s"}}
	exact := Map{"op": "cast", "type": "decimal", "column": "a"}
	stack := Map{"op": "long", "columns": []any{"a"}, "variable": "name", "value": "v"}
	reduce := func(fn string) Map {
		return Map{"op": "group", "keys": []any{"s"}, "aggregates": []any{Map{"fn": fn, "id": "m", "column": "a"}}}
	}
	derive := func(expr Map) Map { return Map{"op": "derive", "expr": expr, "id": "b", "floatReview": true} }
	copyValue := derive(Map{"column": "a"})
	copyValue["annotationRule"] = annotationRule
	log := derive(Map{"prefix": []any{Map{"op": "log"}, Map{"column": "s"}}})
	for _, tt := range []struct {
		name   string
		g      graph
		hold   bool
		fields roundedFields
	}{
		{"source", graph{raw}, false, roundedFields{"a": true}},
		{"cast", graph{raw, stage(left, exact)}, false, roundedFields{"a": true}},
		{"old pivot", graph{raw, stage(left, stack, old)}, true, nil},
		{"missing ancestor check", graph{raw, stage(left, stack, old), stage([]int{1}, project)}, true, nil},
		{"projection", graph{raw, stage(left, project)}, false, roundedFields{}},
		{"new pivot", graph{raw, stage(left, stack, spread("s"))}, false, roundedFields{"x": true, "y": true}},
		{"floating pivot key", graph{raw, stage(left, spread("a"))}, true, nil},
		{"copied value", graph{raw, stage(left, copyValue, spread("b"))}, true, nil},
		{"floating expression", graph{raw, stage(left, log, spread("b"))}, true, nil},
		{"decimal cast", graph{raw, stage(left, exact, spread("a"))}, true, nil},
		{"before stacking", graph{raw, stage(left, exact, stack, spread("s"))}, false, roundedFields{"x": true, "y": true}},
		{"integer count", graph{raw, stage(left, reduce("count"))}, false, roundedFields{}},
		{"mean", graph{raw, stage(left, reduce("mean"), spread("m"))}, true, nil},
		{"left", graph{raw, raw, stage(both, lookup("a", "s"))}, true, nil},
		{"right", graph{raw, raw, stage(both, lookup("s", "a"))}, true, nil},
		{"attached value", graph{raw, raw, stage(both, lookup("s", "s"))}, false, roundedFields{"a": true, "r_a": true}},
		{"other version", graph{raw, stage(left, exact), stage(both, lookup("s", "a"))}, true, nil},
		{"later match", graph{raw, raw, stage(both, lookup("s", "s")), stage([]int{2, 0}, lookup("r_a", "s"))}, true, nil},
		{"removal and reuse", graph{raw, stage(left, project, Map{"op": "derive", "id": "a", "expr": Map{"column": "s"}, "annotationRule": annotationRule})}, false, roundedFields{}},
	} {
		t.Run(tt.name, func(t *testing.T) {
			original := Digest(tt.g)
			fields, ok := tt.g.keyState()
			h := tt.g.review()
			if ok == tt.hold || h.ReviewKeys != tt.hold || h.ReviewUnits || !maps.Equal(fields, tt.fields) || Digest(tt.g) != original {
				t.Fatalf("unreliable decision %#v, %#v", fields, h)
			}
			if f := h.fault(); (f != nil) != tt.hold || tt.hold && f.Code != "KEY_REVIEW" {
				t.Fatal("incorrect gate", f)
			}
		})
	}
}

func TestAdvisoryAgainstSavedFields(t *testing.T) {
	for _, h := range []preparationReview{{}, {ReviewKeys: true}, {ReviewUnits: true}, {ReviewSpread: true}, {ReviewAnnotations: true}, {ReviewKeys: true, ReviewUnits: true, ReviewSpread: true, ReviewAnnotations: true}} {
		expected := Map{}
		h.annotate(expected)
		if Digest(h) != Digest(expected) {
			t.Errorf("Advisory should only add true fields, got %s", Canon(h))
		}
		v := Version{ID: "synthetic"}
		var fields Map
		if Decode(Canon(v), &fields) != nil {
			t.Fatal("invalid example")
		}
		h.annotate(fields)
		if Digest(heldVersion{v, h}) != Digest(fields) {
			t.Error("altered saved version")
		}
	}
}
