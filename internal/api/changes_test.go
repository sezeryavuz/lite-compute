// SPDX-License-Identifier: Apache-2.0
package api

import (
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestChangesAttachment(t *testing.T) {
	// Filter out 4 and 9. Reverse the remaining seven observations.
	raw := []byte{8, 1, 0x77}
	dir := t.TempDir()
	steps := []Map{{"op": "filter"}, {"op": "sort"}}
	fixture := []Map{
		{"before": 9, "after": 7, "version": "1.2.0", "excludedSample": []int{4, 9}, "excluded": []int{4, 9}, "excludedCount": 2,
			"maps": Map{"excluded": ordinalSet{9, 2, 0, Sum(raw[:2])}}},
		{"before": 7, "after": 7, "version": "1.2.0", "movedSample": []int{1, 2, 3, 5, 6, 7}, "movedCount": 6,
			"maps": Map{"moved": ordinalSet{7, 6, 2, Sum(raw[2:])}}},
	}
	for _, change := range []string{"ok", "tail", "missing", "pad", "extra", "overlap", "wrong domain", "offset", "population", "sample", "wrong count", "missing map", "unknown map", "after", "version", "digest", "over budget"} {
		t.Run(change, func(t *testing.T) {
			var history []any
			if Decode(Canon(fixture), &history) != nil {
				t.Fatal("fixture")
			}
			a, b := history[0].(Map), history[1].(Map)
			maps := b["maps"].(Map)
			moved := maps["moved"].(Map)
			buf := append([]byte{}, raw...)
			limit := int64(4)
			switch change {
			case "tail":
				buf = append(buf, 0)
			case "missing":
				buf = buf[:2]
			case "pad":
				buf[2] = 0xb7
				moved["sha256"] = Sum(buf[2:])
			case "extra":
				buf[0] = 7
			case "overlap":
				moved["offset"] = 1
			case "wrong domain":
				moved["rows"] = 8
			case "offset":
				moved["offset"] = -1
			case "population":
				moved["count"] = 5
				b["movedCount"] = 5.
			case "sample":
				a["excludedSample"] = []int{4, 8}
				a["excluded"] = []int{4, 8}
			case "wrong count":
				a["excludedCount"] = 3.
			case "missing map":
				delete(maps, "moved")
			case "unknown map":
				maps["missing"] = moved
			case "after":
				a["after"] = 8.
			case "version":
				b["version"] = "3"
			case "digest":
				moved["sha256"] = Sum(nil)
			case "over budget":
				limit = 2
			}
			if err := os.WriteFile(filepath.Join(dir, "membership"), buf, 0600); err != nil {
				t.Fatal(err)
			}
			n, err := verifyChanges(dir, history, steps, 0, 9, limit)
			if (change == "ok") != (err == nil) || err == nil && n != 3 {
				t.Fatalf("size=%d error=%v", n, err)
			}
		})
	}
}

func TestConversionReview(t *testing.T) {
	dir := t.TempDir()
	body := []byte{5}
	if err := os.WriteFile(filepath.Join(dir, "membership"), body, 0600); err != nil {
		t.Fatal(err)
	}
	for _, example := range []struct {
		label  string
		mutate func(Map, Map)
		valid  bool
	}{
		{"keep", func(m, step Map) {}, true},
		{"replace", func(m, step Map) { delete(step, "keepUnitLabels"); m["unitLabels"] = "target" }, true},
		{"uniform", func(m, step Map) {
			delete(step, "keepUnitLabels")
			delete(step, "unitColumn")
			delete(m, "unitLabels")
			m["unitColumn"] = ""
		}, true},
		{"old", func(m, step Map) { m["version"] = "1.2.0" }, false},
		{"other label", func(m, step Map) { m["unitColumn"] = "other" }, false},
		{"unannounced overwrite", func(m, step Map) { m["unitLabels"] = "target" }, false},
		{"no disposition", func(m, step Map) { delete(m, "unitLabels") }, false},
		{"no field", func(m, step Map) { delete(m, "unitColumn") }, false},
		{"lost row", func(m, step Map) { m["after"] = 2. }, false},
		{"different sample", func(m, step Map) { m["changed"] = []int{2, 3} }, false},
		{"different count", func(m, step Map) { m["changedCount"] = 1. }, false},
	} {
		t.Run(example.label, func(t *testing.T) {
			entry := Map{"version": "1.3.0", "unitLabels": "source", "unitColumn": "label", "before": 3., "after": 3.,
				"changed": []int{1, 3}, "changedSample": []int{1, 3}, "changedCount": 2.,
				"maps": Map{"changed": ordinalSet{3, 2, 0, Sum(body)}}}
			step := Map{"op": "convert", "unitColumn": "label", "keepUnitLabels": true}
			example.mutate(entry, step)
			n, err := verifyChanges(dir, []any{entry}, []Map{step}, 0, 3, 1)
			if (err == nil) != example.valid || err == nil && n != 1 {
				t.Fatal(n, err)
			}
		})
	}
}
