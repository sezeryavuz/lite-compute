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
func TestCompareAllRows(t *testing.T) {
	before := strings.Repeat("{\"residual\":0}\n", 100)
	after := strings.Repeat("{\"residual\":1e-13}\n", 99) + "{\"residual\":1}\n"
	r, err := Rows(strings.NewReader(before), strings.NewReader(after), 100)
	if err != nil || r.Changed != 100 || r.Failed != 1 || len(r.Sample) != 64 {
		t.Fatal(r, err)
	}
	for _, bad := range []string{after + "{}\n", "null\n", "{\"residual\":0,\"residual\":1}\n", ""} {
		if _, e := Rows(strings.NewReader(before), strings.NewReader(bad), 100); e == nil {
			t.Error("invalid detail accepted")
		}
	}
}
