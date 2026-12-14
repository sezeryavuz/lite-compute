// SPDX-License-Identifier: Apache-2.0
package api

import (
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func spreadStep(fn string) Map {
	return Map{"op": "group", "keys": []any{"g"}, "aggregates": []any{
		Map{"fn": "count", "id": "n", "column": "x"},
		Map{"fn": fn, "id": "measure", "column": "x"},
	}}
}

func TestSpreadHistory(t *testing.T) {
	stage := func(parents []int, steps ...any) node {
		return node{Version: Version{Transform: Map{"steps": steps}}, parents: parents}
	}
	raw := node{}
	raw.Table.Schema.Columns = []Column{{ID: "g", Type: "id"}, {ID: "x", Type: "int64", Unit: "m"}}
	left := []int{0}
	sort := Map{"op": "sort", "keys": []any{"g"}}
	project := Map{"op": "project", "columns": []any{"g"}}
	join := Map{"op": "join", "keys": Map{"g": "g"}, "prefix": "copy_", "keyRule": joinRule}
	for _, fn := range []string{"median", "quantile", "iqr", "mad", "count", "missing", "sum", "min", "max", "mean", "variance", "sd"} {
		t.Run(fn, func(t *testing.T) {
			step := spreadStep(fn)
			ordered := fn == "median" || fn == "quantile" || fn == "iqr" || fn == "mad"
			if hasOrderStatistics(step) != ordered {
				t.Fatal("wrong operation boundary")
			}
			for _, rule := range []string{"", "type7@1", "type7@2"} {
				if rule != "" {
					step["orderRule"] = rule
				}
				grouped := stage(left, sort, step)
				for _, g := range []graph{
					{raw, grouped},
					{raw, grouped, stage([]int{1}, project)},
					{raw, grouped, stage([]int{1, 0}, join)},
					{raw, grouped, stage([]int{0, 1}, join)},
				} {
					before := Digest(g)
					h := g.review()
					hold := ordered && rule != "type7@2"
					if h.ReviewSpread != hold || h.ReviewKeys || h.ReviewUnits || before != Digest(g) {
						t.Fatalf("incorrect advisory %q %#v", rule, h)
					}
					if f := h.fault(); (f != nil) != hold || hold && f.Code != "SPREAD_REVIEW" {
						t.Fatal(f)
					}
				}
			}
		})
	}
}

func TestSpreadEvidence(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "membership"), nil, 0600); err != nil {
		t.Fatal(err)
	}
	for _, fn := range []string{"median", "iqr", "mad", "quantile", "mean"} {
		ordered := fn != "mean"
		for _, rule := range []string{"", "type7@1", "type7@2"} {
			for _, reported := range []string{"", "type7@1", "type7@2"} {
				for _, version := range []string{"1.2.0", "1.5.0", "1.6.0"} {
					step := spreadStep(fn)
					entry := Map{"before": 8., "after": 1., "version": version}
					if rule != "" {
						step["orderRule"] = rule
					}
					if reported != "" {
						entry["orderRule"] = reported
					}
					expected := ordered && rule == "type7@2" && reported == rule && version == "1.6.0" ||
						!ordered && rule == "" && reported == "" && version == "1.2.0"
					n, err := verifyChanges(dir, []any{entry}, []Map{step}, 0, 8, 1)
					if (err == nil) != expected || n != 0 {
						t.Fatalf("%s rule=%q reported=%q v=%s %v", fn, rule, reported, version, err)
					}
				}
			}
		}
	}
}
