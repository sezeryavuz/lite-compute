// SPDX-License-Identifier: Apache-2.0
package model

import (
	"math"
	"strconv"
	"strings"
	"testing"
)

func TestThresholdDecimals(t *testing.T) {
	for _, s := range []string{"0", "-0.0000", "0008", "+0001.500e+00", "0.10000", "+.2", "1e-323", "5e-324", "9007199254740992", "9007199254740994", "009007199254740992.000", "1e-324", "1e999", "1e1000", "0x100", "2/3", strings.Repeat("1", 129)} {
		if movesThreshold(s) {
			t.Errorf("unexpected rounding refusal for %q", s)
		}
	}
	for _, s := range []string{"9007199254740993", "-9007199254740993", "0.10000000000000001", "1.00000000000000001", "1.99999999999999999", "6e-324", "100000000000000001e-17", "1." + strings.Repeat("0", 125) + "1"} {
		if !movesThreshold(s) {
			t.Errorf("rounded threshold accepted %q", s)
		}
	}
	for exponent := uint64(0); exponent < 2047; exponent++ {
		// Visit both signs and the endpoints of every exponent field.
		for _, mantissa := range []uint64{0, 1, 1<<52 - 1} {
			x := math.Float64frombits(exponent<<52 | mantissa)
			for _, f := range []float64{x, -x} {
				for _, fmt := range []byte{'g', 'e'} {
					if movesThreshold(strconv.FormatFloat(f, fmt, -1, 64)) {
						t.Fatal(exponent, mantissa)
					}
				}
			}
		}
	}
}
func TestFilterEndpoints(t *testing.T) {
	s := Schema{Format: "parquet", Columns: []Column{{ID: "key", Type: "id"}, {ID: "measure", Type: "float64"}}}
	for _, op := range []string{"lt", "le", "eq", "ne", "ge", "gt", "between"} {
		rule := Map{"column": "key", "op": op}
		r := Map{"where": []any{rule}}
		n := "-9007199254740993"
		if op == "between" {
			rule["bounds"] = []any{"-2e16", n}
		} else {
			rule["value"] = n
		}
		if CheckThresholds(s, r) != nil {
			t.Fatal("identifier treated as float")
		}
		rule["column"] = "measure"
		before := Digest(r)
		f := CheckThresholds(s, r)
		if f == nil || f.Code != "FILTER_PRECISION" || f.Column != "measure" || Digest(r) != before {
			t.Fatal(op)
		}
	}
}
