// SPDX-License-Identifier: Apache-2.0
package verification

import (
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"math"
	"strings"
	"testing"
)

func TestBounds(t *testing.T) {
	cases := []struct {
		key   string
		a, b  any
		close bool
	}{
		{"estimate", 1., 1. + 1e-10, true}, {"estimate", 1., 1. + 1.02e-10, false},
		{"residual", 0., 1e-12, true}, {"residual", 0., 1.01e-12, false},
		{"residual", -2., -2. - 1e-10, true}, {"p", 1e-20, 1e-20 * math.Exp(0.99e-6), true},
		{"p", 1e-20, 1e-20 * math.Exp(1.01e-6), false}, {"p", 1e-99, 0., false},
		{"logP", -1e9, -1e9 - 1e-4, false}, {"adjusted", []any{1e-29}, []any{1e-31}, false},
		{"logAdjusted", []any{nil, -744.}, []any{nil, -744. + 0.99e-6}, true},
		{"logAdjusted", []any{-744., nil}, []any{-744. - 1.01e-6, nil}, false},
		{"logAdjusted", []any{-744., nil}, []any{nil, nil}, false},
		{"adjusted", []any{nil, 1.}, []any{math.SmallestNonzeroFloat64, 1.}, false},
		{"n", 5., 5. + 1e-12, false}, {"record", 3., 3.00000000001, false},
		{"unit", "m", "cm", false}, {"interval", []any{1.}, []any{1., 1.}, false},
		{"estimate", nil, 0., false}, {"interval", []any{1., 2.}, []any{1., 2. + 1e-11}, true},
		{"estimate", math.Inf(1), math.Inf(1), false}, {"mean", math.NaN(), 1., false},
		{"groups", Map{"mean": 1.}, Map{"mean": 1. + 1e-13}, false},
		{"columnMargins", Map{"mean": 1.}, Map{"mean": 1. + 1e-13}, false},
		{"groups", Map{"A": Map{"mean": 1.}}, Map{"A": Map{"mean": 1. + 1e-13}}, true},
	}
	for i, c := range cases {
		var v Report
		v.Compare("estimates", Map{c.key: c.a}, Map{c.key: c.b})
		if (v.Failed == 0) != c.close || v.Changed == 0 || len(v.Sample) != 1 {
			t.Errorf("case %d: %+v", i, v)
		}
	}
}
func TestLogAdjustedOrder(t *testing.T) {
	report := ForRecipe(Map{"method": "bh@1.0.1"})
	before := Map{"logAdjusted": []any{-744., nil}, "adjusted": []any{nil, 1.}}
	after := Map{"logAdjusted": []any{nil, -744.}, "adjusted": []any{1., nil}}
	report.Compare("estimates", before, after)
	if report.Failed != 4 || report.Changed != 4 || len(report.Sample) != 4 {
		t.Fatal(report)
	}
	for i, path := range []string{"adjusted/0", "adjusted/1", "logAdjusted/0", "logAdjusted/1"} {
		if report.Sample[i]["path"] != "estimates/"+path || report.Sample[i]["within"] != false {
			t.Fatal("unlabelled position change", report.Sample[i])
		}
	}
}

func TestCompareAllRows(t *testing.T) {
	before := strings.Repeat("{\"residual\":0}\n", 100)
	after := strings.Repeat("{\"residual\":1e-13}\n", 99) + "{\"residual\":1}\n"
	r, err := Rows(strings.NewReader(before), strings.NewReader(after), 100, nil)
	if err != nil || r.Changed != 100 || r.Failed != 1 || len(r.Sample) != 64 {
		t.Fatal(r, err)
	}
	for _, bad := range []string{after + "{}\n", "null\n", "{\"residual\":0,\"residual\":1}\n", ""} {
		if _, e := Rows(strings.NewReader(before), strings.NewReader(bad), 100, nil); e == nil {
			t.Error("invalid detail accepted")
		}
	}
}

func TestDiagnosticUnits(t *testing.T) {
	for _, tc := range []struct {
		family, operation, before, after, rule string
		ok                                     bool
	}{
		{"binom", "quantile", "4", "4.000000000000001", "exact count", false},
		{"pois", "quantile", "10000000000", "10000000001", "exact count", false},
		{"binom", "density", "1e-40", "1.0000001e-40", "absolute log probability", true},
		{"pois", "cdf", "1e-12", "1.1e-12", "absolute log probability", false},
		{"norm", "survival", "1e-20", "0", "resolved positive probability", false},
		{"norm", "density", "2", "2.00000000001", "absolute plus relative", true},
		{"f", "quantile", "10000000000", "10000000000.5", "absolute plus relative", true},
	} {
		recipe := Map{"method": "distribution@1.0.5", "operation": tc.operation, "distribution": tc.family}
		record := func(v string) *strings.Reader { return strings.NewReader(`{"value":` + v + `}`) }
		r, e := Rows(record(tc.before), record(tc.after), 1, recipe)
		if e != nil || r.Changed != 1 || len(r.Sample) != 1 || r.Sample[0]["rule"] != tc.rule || (r.Failed == 0) != tc.ok {
			t.Errorf("%s %s: %+v %v", tc.family, tc.operation, r, e)
		}
	}
}

func TestReviewTransfer(t *testing.T) {
	current := Map{"tolerances": Policy()}
	for _, tc := range []struct {
		method, family, operation string
		review                    bool
	}{
		{"distribution@1.0.5", "binom", "quantile", true},
		{"distribution@1.0.1", "pois", "density", true},
		{"distribution@1.0.5", "norm", "survival", true},
		{"distribution@1.0.3", "t", "cdf", true},
		{"distribution@1.0.5", "norm", "quantile", false},
		{"distribution@1.0.5", "f", "density", false},
		{"one@1.0.2", "", "", false},
	} {
		recipe := Map{"method": tc.method, "distribution": tc.family, "operation": tc.operation}
		if ReviewTransfer(recipe, nil, "within tolerance") != tc.review ||
			ReviewTransfer(recipe, current, "within tolerance") ||
			ReviewTransfer(recipe, nil, "different") ||
			ReviewTransfer(recipe, nil, "exact match") ||
			ReviewTransfer(recipe, nil, nil) {
			t.Error(tc)
		}
	}
}
