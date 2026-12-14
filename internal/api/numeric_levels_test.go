// SPDX-License-Identifier: Apache-2.0
package api

import (
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestHistoricalNumericLevels(t *testing.T) {
	schema := Schema{Columns: []Column{
		{ID: "x", Type: "float64"}, {ID: "label", Type: "text"}, {ID: "n", Type: "int64"},
	}}
	for _, row := range []struct {
		method, group, response string
		held                    bool
	}{
		{"frequency", "", "x", true}, {"wilson", "", "x", true},
		{"fisher", "label", "x", true}, {"chi_square", "x", "label", true},
		{"profile", "x", "", true}, {"paired", "x", "n", true},
		{"welch", "label", "x", false}, {"anova", "n", "x", false},
		{"describe", "", "x", false}, {"frequency", "n", "label", false},
		{"linear", "", "x", false},
	} {
		r := Map{"method": row.method + "@1.0.0", "group": row.group, "response": row.response,
			"columns": []string{"x"}, "where": []Map{{"column": "x", "op": "eq", "value": "0"}}}
		for _, marker := range []any{nil, "", "unknown@1", NumericLevels} {
			err := savedLevels(schema, r, marker)
			if (err != nil) != (row.held && marker != NumericLevels) || err != nil && err.Code != "LEVEL_REVIEW" {
				t.Errorf("unexpected review for %s with marker %v", row.method, marker)
			}
		}
	}
}
