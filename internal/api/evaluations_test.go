// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"io"
	"math"
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

const evaluatedRows = `{"record":1,"input":0,"value":0.5}
{"record":3,"input":40,"value":null,"logValue":-804.6,"reason":"Below normal binary64 range"}
{"record":4,"input":1e200,"value":null,"reason":"Tail unresolved at this precision"}
`

func evaluationRun(text string) *Run {
	sig := Sum([]byte(text))
	return &Run{
		Dataset: "normal", Detail: Object{SHA: sig, Bytes: int64(len(text))}, Membership: Object{ID: "mask"},
		Result: Result{
			Counts:    Counts{Total: 4, Selected: 4, Used: 3},
			Hashes:    map[string]string{"diagnostics": sig},
			Estimates: Map{"n": float64(3), "values": []any{0.5, nil, nil}, "previewLimit": float64(40), "operation": "sf", "distribution": "norm", "parameters": Map{"location": 0, "scale": 1}},
			Diagnostics: []Map{
				{"record": 1, "input": 0, "value": 0.5},
				{"record": 3, "input": 40, "value": nil, "logValue": -804.6, "reason": "Below normal binary64 range"},
				{"record": 4, "input": 1e200, "value": nil, "reason": unresolvedTail},
			},
		},
		Recipe: Map{"method": "distribution@1.0.5", "distribution": "norm", "operation": "survival", "parameters": Map{"location": 0, "scale": 1}},
	}
}

func TestEvaluationFields(t *testing.T) {
	for _, c := range []struct {
		family, fn, text string
		valid            bool
	}{
		{"binom", "ppf", `"input":0.5,"value":0`, true},
		{"norm", "ppf", `"input":0.1,"value":-1.28`, true},
		{"chisq", "ppf", `"input":0.1,"value":-1`, false},
		{"binom", "ppf", `"input":0.5,"value":1.25`, false},
		{"pois", "ppf", `"input":1,"value":4`, false},
		{"pois", "ppf", `"input":0.5,"value":0,"boundary":true`, false},
		{"pois", "pmf", `"input":0.5,"value":0.5`, false},
		{"f", "cdf", `"input":-1,"value":0.5`, false},
		{"norm", "pdf", `"input":-1,"value":1.6`, true},
		{"norm", "sf", `"input":6,"value":1e-9,"logValue":-20.7`, true},
		{"norm", "sf", `"input":40,"value":null,"logValue":-805,"reason":"Below normal binary64 range"`, true},
		{"binom", "sf", `"input":4,"value":0,"boundary":true`, true},
		{"binom", "sf", `"input":4,"value":0,"boundary":false`, false},
		{"binom", "sf", `"input":4,"value":0,"boundary":true,"logValue":-900`, false},
		{"norm", "cdf", `"input":0,"value":1.2`, false},
		{"norm", "sf", `"input":0,"value":0`, false},
		{"norm", "pdf", `"input":0,"value":-1`, false},
		{"norm", "sf", `"input":0,"value":null`, false},
		{"norm", "sf", `"input":0,"reason":"Tail unresolved at this precision"`, false},
		{"norm", "sf", `"input":0,"value":null,"reason":"unknown"`, false},
		{"norm", "sf", `"input":0,"value":null,"logValue":-3,"reason":"Below normal binary64 range"`, false},
		{"norm", "sf", `"input":0,"value":null,"logValue":-900,"reason":"Tail unresolved at this precision"`, false},
		{"norm", "sf", `"input":"0","value":0.5`, false},
		{"norm", "sf", `"input":0,"value":0.5,"unknown":true`, false},
	} {
		var row Map
		if Decode([]byte(`{"record":1,`+c.text+"}"), &row) != nil || evaluationFields(row, c.family, c.fn) != c.valid {
			t.Errorf("%s %s %s", c.family, c.fn, c.text)
		}
	}
	for _, k := range []string{"input", "value", "logValue"} {
		row := Map{"record": 1, "input": 0.0, "value": 0.5, k: math.Inf(1)}
		if evaluationFields(row, "norm", "sf") {
			t.Errorf("accepted nonfinite %s", k)
		}
	}
	if evaluationFunction("extra", "cdf") != "" || evaluationFunction("binom", "other") != "" {
		t.Error("unsupported operation")
	}
}

func TestEvaluationRead(t *testing.T) {
	original := func() *evaluationStream {
		return newEvaluationStream(strings.NewReader(evaluatedRows), evaluationRun(evaluatedRows), []byte{13}, "sf")
	}
	report := evaluationDifferences(t.Context(), original(), original(), 0, 1)
	if report == nil || report.Total != 1 || report.Unresolved != 1 || report.Shared != 3 || report.InputChanges != 0 || report.OutputChanges != 0 || report.Items[0]["change"] != "unresolved" || report.Items[0]["record"] != 4 {
		t.Fatal("unresolved tails were reported as equal")
	}
	bad := func(r *Run, text string, mask byte) {
		t.Helper()
		right := newEvaluationStream(strings.NewReader(text), r, []byte{mask}, "sf")
		if evaluationDifferences(t.Context(), original(), right, 50, 1) != nil {
			t.Fatal("page escaped a failed check")
		}
	}
	for _, mask := range []byte{0, 1, 5, 7, 9, 11, 14, 15, 29, 255} {
		bad(evaluationRun(evaluatedRows), evaluatedRows, mask)
	}
	for _, mutate := range []func(*Run){
		func(r *Run) { r.Detail.Bytes++ },
		func(r *Run) { r.Detail.Bytes = 4*MiB + 1 },
		func(r *Run) { r.Detail.SHA = "absent" },
		func(r *Run) { r.Result.Hashes["diagnostics"] = "changed" },
		func(r *Run) { r.Result.Counts.Used = 10001 },
		func(r *Run) { r.Result.Estimates["n"] = 2.0 },
		func(r *Run) { r.Result.Estimates["values"] = []any{0.5, nil, 0} },
		func(r *Run) { r.Result.Estimates["parameters"] = Map{"scale": 2} },
		func(r *Run) { r.Result.Estimates["distribution"] = Map{} },
		func(r *Run) { r.Result.Estimates["previewLimit"] = 1.0 },
		func(r *Run) { r.Result.Diagnostics[1]["logValue"] = -805 },
		func(r *Run) { r.Result.Diagnostics = r.Result.Diagnostics[:2] },
	} {
		r := evaluationRun(evaluatedRows)
		mutate(r)
		bad(r, evaluatedRows, 13)
	}
	for _, field := range []string{`"record":3`, `"record":2`, `"record":5`, `"record":4.5`, `"record":4,"record":4`, `"record":null`, `"record":4,`, strings.Repeat(" ", 1024) + `"record":4`} {
		text := strings.Replace(evaluatedRows, `"record":4`, field, 1)
		bad(evaluationRun(text), text, 13)
	}
	for _, text := range []string{"", evaluatedRows[:36], evaluatedRows + evaluatedRows, evaluatedRows + "xxx"} {
		bad(evaluationRun(text), text, 13)
	}
	altered := strings.Replace(evaluatedRows, "1e200", "1e201", 1)
	r := evaluationRun(evaluatedRows)
	r.Result.Diagnostics[2]["input"] = 1e201
	bad(r, altered, 13)
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	target := newEvaluationStream(io.MultiReader(strings.NewReader(evaluatedRows[:35]), cancelRead{cancel, strings.NewReader(evaluatedRows[35:])}), evaluationRun(evaluatedRows), []byte{13}, "sf")
	if evaluationDifferences(ctx, original(), target, 0, 1) != nil || ctx.Err() == nil {
		t.Fatal("cancelled comparison returned a page")
	}
}

func TestEvaluationSettings(t *testing.T) {
	original := evaluationRun(evaluatedRows)
	v := &Version{}
	other := evaluationRun(evaluatedRows)
	other.Recipe["exploratory"] = true
	other.Result.Hashes["uncertainty"] = "exploratory"
	if !evaluationComparable(original, other, v, v) {
		t.Error("expected valid descriptive comparison")
	}
	for _, mutate := range []func(*Run, *Version){
		func(r *Run, w *Version) { r.Environment = Map{"different": true} },
		func(r *Run, w *Version) { r.Membership.ID = "" },
		func(r *Run, w *Version) { r.Dataset = "other" },
		func(r *Run, w *Version) { r.Recipe["operation"] = "cdf" },
		func(r *Run, w *Version) { r.Recipe["response"] = "other" },
		func(r *Run, w *Version) { r.Recipe["design"] = Map{"kind": "paired"} },
		func(r *Run, w *Version) { r.Recipe["parameters"] = Map{"location": 1, "scale": 1} },
		func(r *Run, w *Version) { r.Result.Hashes["units"] = "different" },
		func(r *Run, w *Version) { w.Table.Schema.Columns = []Column{{ID: "x", Unit: "m"}} },
		func(r *Run, w *Version) { w.Origin = Map{"different": true} },
	} {
		r := evaluationRun(evaluatedRows)
		w := &Version{}
		mutate(r, w)
		if evaluationComparable(original, r, v, w) || evaluationComparable(r, original, w, v) {
			t.Error("incompatible pair")
		}
	}
	var page evaluationPage
	if page.pair(Map{"input": 1, "value": 0.5}, Map{"input": 1, "value": 0.25}) != "output" || page.OutputChanges != 1 || page.InputChanges != 0 {
		t.Error("output-only change lost")
	}
}
