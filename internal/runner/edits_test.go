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

func TestVisitReport(t *testing.T) {
	schema := func() Schema {
		return Schema{Format: "csv", Columns: []Column{
			{ID: "sample", Type: "id"}, {ID: "visit", Type: "text"}, {ID: "note", Type: "text"},
		}}
	}
	right := schema()
	q := Request{Action: "compare", Schema: schema(), Right: &right, Limits: Profiles["small"], Recipe: Map{"leftRows": 4, "rightRows": 4, "key": "sample", "visit": "visit"}}
	move := func(from, to int) Map {
		return Map{"operation": "moved", "column": "ordinal", "record": from, "otherRecord": to, "before": from, "after": to}
	}
	cell := func(from, to int, field string) Map {
		return Map{"record": from, "otherRecord": to, "column": field, "before": "x", "after": "y"}
	}
	check := func(fields Map, edits ...Map) bool {
		report := Map{"alignment": "unit_visit", "key": "sample", "visit": "visit", "edits": edits, "changed": len(edits), "skipped": []Map{}, "truncated": false}
		for k, v := range fields {
			if v == false {
				delete(report, k)
			} else {
				report[k] = v
			}
		}
		r := &Result{Estimates: report, Hashes: map[string]string{"used": Digest([]any{})}}
		return validOutput(q, Output{Result: r})
	}
	good := []Map{move(1, 2), cell(1, 2, "note"), move(2, 1)}
	if !check(nil, good...) {
		t.Fatal("refused matching visit")
	}
	for _, f := range []Map{
		{"alignment": "unique"}, {"visit": nil}, {"visit": false}, {"visit": "sample"}, {"visit": "note"},
		{"key": "visit"}, {"key": nil}, {"key": false}, {"visit": "visit", "extra": 1},
		{"alignment": "non_unique", "key": nil}, {"alignment": "ordinal", "key": nil},
	} {
		if check(f, good...) {
			t.Fatal("changed visit proof", f)
		}
	}
	for _, edits := range [][]Map{
		{cell(1, 1, "sample")}, {cell(1, 1, "visit")}, {cell(1, 2, "note")},
		{move(1, 2), cell(1, 2, "visit")}, {move(1, 2), move(1, 3)},
		{move(1, 2), move(3, 2)}, {move(1, 3), cell(3, 3, "note")},
		{move(1, 2), cell(2, 2, "note")}, {move(1, 2), cell(1, 3, "note")},
	} {
		if check(nil, edits...) {
			t.Fatal("invalid record binding", edits)
		}
	}
	for _, reason := range []string{"rounded", "mixed", "censor-left", "censor-right", "history"} {
		switch reason {
		case "rounded":
			q.Schema.Columns[1].Type = "float64"
			right.Columns[1].Type = "float64"
		case "mixed":
			q.Schema.Columns[1].Unit = "mixed"
			right.Columns[1].Unit = "mixed"
		case "censor-left":
			q.Schema.Columns[1].NullReasons = map[string]string{"L": "left_censored"}
		case "censor-right":
			right.Columns[1].NullReasons = map[string]string{"R": "right_censored"}
		case "history":
			q.Recipe["unsafeKey"] = true
		}
		if check(nil, good...) || !check(Map{"key": nil, "visit": false, "alignment": "unverified"}, cell(1, 1, "note")) {
			t.Fatal("identity under review", reason)
		}
		q.Schema, right = schema(), schema()
		delete(q.Recipe, "unsafeKey")
	}
	for _, invalid := range []any{"", "sample", false, nil} {
		q.Recipe["visit"] = invalid
		if check(nil, good...) {
			t.Fatal("invalid visit request", invalid)
		}
	}
	delete(q.Recipe, "visit")
	if check(nil, good...) {
		t.Fatal("unexpected visit proof")
	}
}
