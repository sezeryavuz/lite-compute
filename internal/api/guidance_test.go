// SPDX-License-Identifier: Apache-2.0
package api

import (
	"slices"
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestCatalogueDetails(t *testing.T) {
	seen := map[string]bool{}
	for _, d := range catalogue {
		g, ok := methodGuide[d.key]
		if !ok || seen[d.key] || !strings.HasSuffix(g.question, "?") || g.units == "" || g.eligibility == "" || g.reference == "" {
			t.Fatalf("missing or duplicate entry for %s", d.key)
		}
		seen[d.key] = true
		for name, profile := range Profiles {
			m := d.guidance(profile)
			limits := m["limits"].(Map)
			if limits["cells"] != profile.Cells || limits["designRows"] != profile.X || !slices.Contains(m["designs"].([]string), d.design) {
				t.Fatalf("profile mismatch for %s on %s", d.key, name)
			}
		}
	}
	if len(seen) != len(methodGuide) {
		t.Fatal("unlisted method guidance")
	}
}

func TestDistinctColumnAssignment(t *testing.T) {
	id := Column{Type: "id", ID: "unit"}
	arm := Column{Type: "bool", ID: "arm"}
	outcome := Column{Type: "decimal", Unit: "kg", ID: "value"}
	other := Column{Type: "decimal", Unit: "1", ID: "factor"}
	mixed := Column{Type: "int64", Unit: "mixed", ID: "mass"}
	temp := Column{Type: "decimal", Unit: "°C", ID: "temperature"}
	limit := Column{Type: "decimal", Unit: "kg", ID: "traces", NullReasons: map[string]string{"trace": "left_censored"}}
	labels := Column{Type: "category", ID: "condition", Levels: []string{"dark", "light"}}
	for _, test := range []struct {
		k         string
		available bool
		columns   []Column
	}{
		{"wilson", false, []Column{arm, arm}},
		{"fisher", false, []Column{arm, arm, arm}},
		{"chi_square", true, []Column{id, arm, arm}},
		{"frequency", true, []Column{limit}},
		{"welch", false, []Column{arm, outcome}},
		{"welch", true, []Column{outcome, id, arm}},
		{"welch", true, []Column{arm, outcome, id}},
		{"paired", false, []Column{arm, outcome, mixed}},
		{"welch_anova", false, []Column{arm, limit, id}},
		{"linear", true, []Column{id, outcome, labels}},
		{"hc3", false, []Column{other, labels}},
		{"linear", false, []Column{id, arm, labels}},
		{"covariance", true, []Column{temp, other}},
		{"spearman", false, []Column{labels, outcome}},
		{"describe", false, []Column{limit}},
		{"holm", false, []Column{outcome}},
		{"bh", true, []Column{other}},
		{"norm", false, []Column{temp}},
		{"norm", true, []Column{temp, outcome}},
	} {
		idx := slices.IndexFunc(catalogue, func(d descriptor) bool { return d.key == test.k })
		reason := compatibility(catalogue[idx], Schema{Format: "csv", Columns: test.columns})
		if (reason == "") != test.available {
			t.Errorf("%s expected available=%t, reason=%q", test.k, test.available, reason)
		}
	}
}
