// SPDX-License-Identifier: Apache-2.0
package runner

import (
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"strings"
	"testing"
)

func TestEditReport(t *testing.T) {
	table := Schema{Format: "csv", Columns: []Column{{ID: "sample", Type: "id"}, {ID: "note", Type: "text"}}}
	q := Request{Action: "compare", Schema: table, Right: &table, Limits: Profiles["small"], Recipe: Map{"leftRows": 3, "rightRows": 3, "key": "sample"}}
	makeResult := func() (*Result, Map) {
		cell := Map{"record": 1, "otherRecord": 1, "column": "note", "before": "x", "after": "y"}
		report := Map{"alignment": "unique", "key": "sample", "edits": []Map{cell}, "skipped": []Map{}, "changed": 1, "truncated": false}
		return &Result{Estimates: report, Hashes: map[string]string{"used": Digest([]any{})}}, cell
	}
	valid := func(r *Result) bool { return validOutput(q, Output{Result: r}) }
	good, cell := makeResult()
	if !valid(good) {
		t.Fatal("refused edit")
	}
	cell["before"] = strings.Repeat("Ø", 256)
	cell["beforeClipped"] = true
	if !valid(good) {
		t.Fatal("refused prefix")
	}
	for _, edit := range []Map{
		{"record": 0}, {"otherRecord": 4}, {"otherRecord": nil}, {"column": "secret"},
		{"column": "sample"}, {"operation": "removed"}, {"before": map[string]any{}}, {"before": true},
		{"extra": 123}, {"beforeClipped": true}, {"before": strings.Repeat("x", 257)}, {"before": "y"},
	} {
		r, c := makeResult()
		for key, value := range edit {
			c[key] = value
		}
		if valid(r) {
			t.Fatal("accepted", edit)
		}
	}
	for field, value := range (Map{"key": "note", "changed": 2, "skipped": []Map{{"column": "sample", "reason": "type"}}, "truncated": true, "alignment": "ordinal", "data": []any{1}}) {
		r, _ := makeResult()
		r.Estimates[field] = value
		if valid(r) {
			t.Fatal("accepted", field)
		}
	}
	r, c := makeResult()
	r.Estimates["edits"] = []Map{c, c}
	r.Estimates["changed"] = 2
	if valid(r) {
		t.Fatal("accepted repeated edit")
	}
}
