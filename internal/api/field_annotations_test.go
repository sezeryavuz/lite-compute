// SPDX-License-Identifier: Apache-2.0
package api

import (
	"maps"
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestAnnotationHistory(t *testing.T) {
	stage := func(parents []int, steps ...any) node {
		return node{Version: Version{Transform: Map{"steps": steps}}, parents: parents}
	}
	sort := Map{"op": "sort", "keys": []any{"x"}}
	join := Map{"op": "join", "keys": Map{"x": "x"}, "prefix": "ref_", "keyRule": joinRule}
	field := Map{"column": "x"}
	for _, tc := range []struct {
		name    string
		step    Map
		applies bool
	}{
		{"instant", Map{"op": "cast", "type": "timestamp", "column": "x"}, true},
		{"copy", Map{"op": "derive", "id": "alias", "expr": field}, true},
		{"packed copy", Map{"op": "derive", "id": "alias", "expr": Map{"prefix": []any{field}}}, true},
		{"date", Map{"op": "cast", "type": "date", "column": "x"}, false},
		{"literal", Map{"op": "derive", "id": "alias", "expr": Map{"literal": "x", "type": "text"}}, false},
		{"arithmetic", Map{"op": "derive", "id": "alias", "expr": Map{"op": "abs", "args": []any{field}}}, false},
		{"packed arithmetic", Map{"op": "derive", "id": "alias", "expr": Map{"prefix": []any{Map{"op": "abs"}, field}}}, false},
		{"filter", Map{"op": "filter", "expr": field}, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			for _, rule := range []any{"absent", nil, "field-annotations@0", "field-annotations@1"} {
				step := maps.Clone(tc.step)
				if rule != "absent" {
					step["annotationRule"] = rule
				}
				prepared := stage([]int{0}, step)
				for _, g := range []graph{
					{{}, prepared},
					{{}, prepared, stage([]int{1}, sort)},
					{{}, prepared, stage([]int{1, 0}, join)},
					{{}, prepared, stage([]int{0, 1}, join)},
				} {
					before := Digest(g)
					flags := g.review()
					expected := tc.applies && rule != "field-annotations@1" || !tc.applies && rule != "absent"
					if flags.ReviewAnnotations != expected || flags.ReviewKeys || flags.ReviewSpread || flags.ReviewUnits || Digest(g) != before {
						t.Fatalf("rule=%v review=%#v", rule, flags)
					}
					if f := flags.fault(); (f != nil) != expected || expected && f.Code != "ANNOTATION_REVIEW" {
						t.Fatal(f)
					}
				}
				denied := rule != "absent" && (!tc.applies || rule != "field-annotations@1")
				if f := pinAnnotations(step); (f != nil) != denied || denied && f.Code != "ANNOTATION_REVIEW" {
					t.Fatal(f)
				}
				if !denied && tc.applies && step["annotationRule"] != "field-annotations@1" {
					t.Fatal("missing rule")
				}
			}
		})
	}
}

func TestAnnotationEvidence(t *testing.T) {
	dir := t.TempDir()
	data := []byte{1}
	if err := os.WriteFile(filepath.Join(dir, "membership"), data, 0600); err != nil {
		t.Fatal(err)
	}
	samples := []any{1.}
	for i, base := range []Map{
		{"op": "cast", "type": "timestamp", "column": "x"},
		{"op": "derive", "expr": Map{"column": "x"}, "id": "y"},
		{"op": "cast", "type": "decimal", "column": "x"},
	} {
		for _, sent := range []string{"", "field-annotations@1", "field-annotations@0"} {
			for _, received := range []string{"", "field-annotations@1", "field-annotations@0"} {
				for _, version := range []string{"1.2.0", "1.6.0", "1.7.0"} {
					step := maps.Clone(base)
					if sent != "" {
						step["annotationRule"] = sent
					}
					audit := Map{"before": 1., "after": 1., "version": version, "changedCount": 1.,
						"changedSample": samples, "changed": samples, "maps": Map{"changed": Map{
							"offset": 0., "count": 1., "rows": 1., "sha256": Sum(data),
						}}}
					if received != "" {
						audit["annotationRule"] = received
					}
					pass := i < 2 && sent == "field-annotations@1" && sent == received && version == "1.7.0" ||
						i == 2 && sent == "" && received == "" && version == "1.2.0"
					n, e := verifyChanges(dir, []any{audit}, []Map{step}, 0, 1, 1)
					if (e == nil) != pass || pass && n != 1 {
						t.Fatalf("%v rule=%q report=%q version=%s %v", base["op"], sent, received, version, e)
					}
				}
			}
		}
	}
}
