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
	unverified, _ := makeResult()
	unverified.Estimates["alignment"], unverified.Estimates["key"] = "unverified", nil
	nonUnique, _ := makeResult()
	nonUnique.Estimates["alignment"], nonUnique.Estimates["key"] = "non_unique", nil
	if valid(unverified) || !valid(nonUnique) {
		t.Fatal("unverified requires a reason apart from completeness and uniqueness")
	}
	for _, cause := range []string{"ancestor", "binary64", "mixed", "left", "right"} {
		left, right := table, table
		left.Columns = append([]Column(nil), table.Columns...)
		right.Columns = append([]Column(nil), table.Columns...)
		q.Schema, q.Right = left, &right
		switch cause {
		case "ancestor":
			q.Recipe["unsafeKey"] = true
		case "binary64":
			left.Columns[0].Type, right.Columns[0].Type = "float64", "float64"
		case "mixed":
			left.Columns[0].Unit, right.Columns[0].Unit = "mixed", "mixed"
			left.Columns[0].Type, right.Columns[0].Type = "int64", "int64"
		case "left":
			left.Columns[0].NullReasons = map[string]string{"ND": "left_censored"}
		case "right":
			right.Columns[0].NullReasons = map[string]string{"ND": "right_censored"}
		}
		if valid(good) || valid(nonUnique) || !valid(unverified) {
			t.Fatal("incorrect key proof", cause)
		}
		delete(q.Recipe, "unsafeKey")
	}
	q.Schema, q.Right = table, &table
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
