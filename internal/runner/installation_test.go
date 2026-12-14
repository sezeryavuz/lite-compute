// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"math"
	"os"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Seven complete specimens, hand moments and the independently frozen
// two-sided Welch values in tests/science/reference.tsv.
func independentAssay() *Result {
	return &Result{
		Counts: Counts{Total: 7, Selected: 7, Used: 7},
		Estimates: Map{
			"direction": "B minus A", "unit": "mg/L", "estimate": 2.0, "df": 5.0,
			"alternative": "two-sided", "confidence": 0.95, "null": 0.0,
			"statistic": 2.1908902300206643, "se": 0.9128709291752769, "p": 0.080006858958393059,
			"interval": []any{-0.34660942881841106, 4.3466094288184109},
			"groups": Map{
				"A": Map{"n": 3.0, "mean": 11.0, "variance": 1.0},
				"B": Map{"n": 4.0, "mean": 13.0, "variance": 2.0},
			},
		},
	}
}

func TestInstallationAnswer(t *testing.T) {
	if !installationAnswer(independentAssay()) || installationAnswer(nil) {
		t.Fatal("reference or absent result")
	}
	alterations := []func(*Result){
		func(r *Result) { r.Counts.Used-- },
		func(r *Result) { r.Counts.Selected++ },
		func(r *Result) { r.Counts.Total++ },
		func(r *Result) { r.Estimates["direction"] = "A minus B" },
		func(r *Result) { r.Estimates["alternative"] = "greater" },
		func(r *Result) { r.Estimates["confidence"] = 0.9 },
		func(r *Result) { r.Estimates["null"] = 1.0 },
		func(r *Result) { r.Estimates["unit"] = "ug/L" },
		func(r *Result) { r.Estimates["df"] = 4.999999999999999 },
		func(r *Result) { r.Estimates["estimate"] = 2.001 },
		func(r *Result) { r.Estimates["p"] = 0.08 },
		func(r *Result) { r.Estimates["p"] = 0.080006858968393 },
		func(r *Result) { r.Estimates["p"] = math.NaN() },
		func(r *Result) { r.Estimates["statistic"] = math.Inf(1) },
		func(r *Result) { r.Estimates["se"] = false },
		func(r *Result) { delete(r.Estimates, "p") },
		func(r *Result) { r.Estimates["interval"] = nil },
		func(r *Result) { r.Estimates["interval"] = []any{1.0} },
		func(r *Result) { r.Estimates["interval"].([]any)[0] = -0.347 },
		func(r *Result) { r.Estimates["interval"].([]any)[1] = 4.347 },
		func(r *Result) { r.Estimates["groups"] = nil },
		func(r *Result) { r.Estimates["groups"].(Map)["A"].(Map)["n"] = 4.0 },
		func(r *Result) { r.Estimates["groups"].(Map)["A"].(Map)["mean"] = 13.0 },
		func(r *Result) { r.Estimates["groups"].(Map)["B"].(Map)["variance"] = 0.0 },
		func(r *Result) { r.Estimates["groups"].(Map)["third"] = Map{} },
	}
	for i, alter := range alterations {
		r := independentAssay()
		alter(r)
		if installationAnswer(r) {
			t.Errorf("accepted alteration %d", i)
		}
	}
}

func TestInstallationCleanupOnFailure(t *testing.T) {
	temp := t.TempDir()
	t.Setenv("TMPDIR", temp)
	entries := func() {
		items, err := os.ReadDir(temp)
		if err != nil || len(items) != 0 {
			t.Fatal("calculation check left temporary data")
		}
	}
	for _, components := range []Components{Core, Columnar, AllComponents} {
		// This fixture has neither an application library nor a worker tree.
		engine := Engine{Runtime: t.TempDir(), Components: components}
		if engine.CheckInstallation() == nil {
			t.Fatalf("component level %d passed", components)
		}
		entries()
	}
	t.Setenv("TMPDIR", temp+"/missing")
	if (Engine{}).CheckInstallation() == nil {
		t.Fatal("missing scratch accepted")
	}
	entries()
}
