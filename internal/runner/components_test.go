// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestDisabledStages(t *testing.T) {
	core := Engine{Components: Core}
	if core.ProbeRuntime(t.TempDir(), Profiles["small"]) != nil {
		t.Fatal("unexpected runtime probe")
	}
	for _, format := range []string{"csv", "tsv", "parquet", "json", "jsonl", "csv@1.1.0", ""} {
		for _, action := range []string{"probe", "validate", "inspect", "records", "preview", "run", "stats", "stats-probe", "transform", "compare"} {
			// No installation is present. A dispatch would fail with a different code.
			out := core.Run(t.Context(), Request{Action: action, Schema: Schema{Format: format}}, "", "", "")
			if out.Error == nil || out.Error.Code != "READER" {
				t.Fatalf("%q %q: %v", action, format, out.Error)
			}
		}
	}
	column := Engine{Components: Columnar}
	for _, action := range []string{"preview", "run", "stats", "stats-probe", "compare-diagnostics", "other"} {
		out := column.Run(t.Context(), Request{Action: action, Schema: Schema{Format: "csv"}}, "", "", "")
		if out.Error == nil || out.Error.Code != "COMPONENT" {
			t.Fatalf("%q: %v", action, out.Error)
		}
	}
	for _, e := range []Engine{core, column, {}} {
		if e.checkStage(Request{Action: "run", Schema: Schema{Format: "csv@1.0.0"}}) != nil {
			t.Fatal("exact unavailable")
		}
	}
}

func TestUnreviewedFilterStopsBeforeDispatch(t *testing.T) {
	for _, action := range []string{"preview", "run"} {
		q := Request{Action: action, Schema: Schema{Format: "parquet", Columns: []Column{{ID: "x", Type: "float64"}}}, Recipe: Map{"where": []any{Map{"column": "x", "op": "lt", "value": "9007199254740993"}}}}
		out := (Engine{}).Run(t.Context(), q, "", "", "")
		if out.Error == nil || out.Error.Code != "FILTER_PRECISION" || out.Error.Column != "x" {
			t.Fatalf("selection dispatched for %s", action)
		}
	}
}
