// SPDX-License-Identifier: Apache-2.0
package runner

import (
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"maps"
	"strconv"
	"testing"
)

func TestDiagnosticReport(t *testing.T) {
	q := Request{Action: "compare-diagnostics", Limits: Profiles["small"], Recipe: Map{"method": "linear@1.0.0"}}
	ok := func(changed, failed float64, sample ...any) bool {
		return validOutput(q, Output{Comparison: Map{"changed": changed, "failed": failed, "sample": sample}})
	}
	first := Map{"path": "diagnostics/0/residual", "within": true, "rule": "absolute plus relative", "reference": 0., "observed": 1e-13}
	last := Map{"path": "diagnostics/88", "within": false, "rule": "object keys"}
	if !ok(1, 0, first) || !ok(2, 1, first, last) {
		t.Fatal("valid report refused")
	}
	for index, edit := range []Map{
		{"path": "estimates/0/residual"}, {"path": "diagnostics/500000/residual"},
		{"path": "diagnostics/0/estimate"}, {"path": "diagnostics/00/residual"}, {"path": "diagnostics/0/record"},
		{"path": "diagnostics/0/residual/more"}, {"path": "diagnostics/0/value~"},
		{"within": false}, {"rule": "unrecognized"}, {"observed": 1.},
		{"reference": 1e-13}, {"observed": "text"}, {"unexpected": true},
	} {
		altered := maps.Clone(first)
		maps.Copy(altered, edit)
		if ok(1, 0, altered) {
			t.Errorf("bad change %d accepted", index)
		}
	}
	if ok(1, 0, nil) || ok(1, 1, first) || ok(1, 0, last) || ok(2, 0, first, first) {
		t.Error("inconsistent sample accepted")
	}
	sample := []any{}
	for i := range 64 {
		item := maps.Clone(first)
		item["path"] = "diagnostics/" + strconv.Itoa(i) + "/residual"
		sample = append(sample, item)
	}
	if !ok(65, 0, sample...) || ok(65, 1, sample...) || ok(1e23, 0, sample...) {
		t.Error("invalid bounded count")
	}
	sample[63] = last // The first exception must replace the last example even when the sample was already full.
	if !ok(89, 1, sample...) || ok(89, 0, sample...) || ok(89, 27, sample...) {
		t.Error("invalid failing count")
	}
	q.Recipe = Map{"method": "distribution@1.0.5", "distribution": "pois", "operation": "quantile"}
	count := maps.Clone(first)
	count["path"] = "diagnostics/40/value"
	count["reference"] = 1e10
	count["observed"] = 1e10 + 1
	if ok(1, 0, count) {
		t.Error("count change mistaken for an ordinary rounding error")
	}
	count["rule"] = "exact count"
	count["within"] = false
	if !ok(1, 1, count) {
		t.Error("valid failed comparison refused")
	}
}
