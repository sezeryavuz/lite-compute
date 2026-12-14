// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// The schema and wire types are independent of the calculation method.
// Neither a record read nor a two-version comparison may lose a place.
func TestRecordScale(t *testing.T) {
	q := Request{Action: "records", Limits: Profiles["small"], Schema: Schema{Format: "csv", Columns: []Column{{ID: "depth", Type: "decimal"}}}, Window: &Window{Total: 1, Limit: 1}}
	test := func(value any, want bool) {
		t.Helper()
		r := Observation{Ordinal: 1, Values: []any{value}, Span: []int{2, 2}}
		if validOutput(q, Output{Records: &Records{Items: []Observation{r}}}) != want {
			t.Errorf("unexpected acceptance for %s, scale %d, value %v, want %v", q.Schema.Format, q.Schema.Columns[0].Scale, value, want)
		}
	}
	for scale := 0; scale <= 38; scale++ {
		q.Schema.Columns[0].Scale = scale
		whole := strings.Repeat("9", 38-scale)
		if whole == "" {
			whole = "0"
		}
		suffix := ""
		if scale > 0 {
			suffix = "." + strings.Repeat("9", scale)
		}
		test(whole+suffix, true)
		test("-"+whole+suffix, true)
		test("1"+strings.TrimPrefix(whole, "0")+suffix, false)
		if scale == 0 {
			test("1.0", false)
		} else {
			test("1", false)
		}
	}
	q.Schema.Columns[0].Scale = 8
	for _, value := range []any{"-0.00000001", "0.00000000", "1.00000000", nil} {
		test(value, true)
	}
	for _, value := range []any{1e-8, "1E-8", "-0.00000000", "0.0000000", "0.000000010", "00.00000001"} {
		test(value, false)
	}
	q.Schema.Format = "csv@1.0.0"
	q.Schema.Columns[0].Scale = 0
	for _, value := range []string{"0", "-0.000001", "999999999.999999"} {
		test(value, true)
	}
	for _, value := range []string{"-0", "0.0", "0.0000001", "1000000000"} {
		test(value, false)
	}
}

func TestChangeScale(t *testing.T) {
	table := Schema{Format: "csv", Columns: []Column{{ID: "sample", Type: "id"}, {ID: "depth", Type: "decimal", Scale: 8}}}
	q := Request{Action: "compare", Schema: table, Right: &table, Limits: Profiles["small"], Recipe: Map{"leftRows": 1, "rightRows": 1, "key": "sample"}}
	cell := Map{"record": 1, "otherRecord": 1, "column": "depth", "before": "0.00000001", "after": "0.00000002"}
	changes := Map{"alignment": "unique", "key": "sample", "edits": []Map{cell}, "skipped": []Map{}, "changed": 1, "truncated": false}
	out := Output{Result: &Result{Estimates: changes, Hashes: map[string]string{"used": Digest([]any{})}}}
	if !validOutput(q, out) {
		t.Fatal("valid edit rejected")
	}
	for _, side := range []string{"before", "after"} {
		original := cell[side]
		for _, wrong := range []any{"0.000000000", "1.00", "1e-8", 0.00000001, strings.Repeat("9", 31) + ".00000000"} {
			cell[side] = wrong
			if validOutput(q, out) {
				t.Errorf("accepted %s value %v", side, wrong)
			}
		}
		cell[side] = original
	}
}
