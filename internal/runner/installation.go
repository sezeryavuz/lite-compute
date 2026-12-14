// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"context"
	"errors"
	"math"
	"os"
	"path/filepath"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

const installationCSV = "sample,arm,level\n" +
	"001,A,10\n002,A,11\n003,A,12\n004,B,12\n005,B,12\n006,B,13\n007,B,15\n"

func installationRequest() Request {
	return Request{
		Action: "validate", Limits: Profiles["small"],
		Schema: Schema{Format: "csv", Columns: []Column{
			{ID: "sample", Name: "sample", Type: "id"},
			{ID: "arm", Name: "arm", Type: "text"},
			{ID: "level", Name: "level", Type: "int64", Unit: "mg/L"},
		}},
	}
}

// CheckInstallation runs only after the ordinary integrity and isolation
// probes. No external filename, recipe, library or listener participates.
func (e Engine) CheckInstallation() (err error) {
	if !e.Statistics() {
		return errors.New("numerical checks require the statistics component")
	}
	base, err := os.MkdirTemp("", "litecompute-check-")
	if err != nil {
		return errors.New("cannot create calculation check directory")
	}
	defer func() {
		if os.RemoveAll(base) != nil {
			err = errors.New("cannot remove calculation check directory")
		}
	}()
	dir, err := filepath.Abs(base)
	if err != nil {
		return errors.New("cannot locate calculation check directory")
	}
	q := installationRequest()
	if workspaceFault(dir, q.Limits) != "" {
		return errors.New("calculation check needs private scratch with the protected reserve")
	}
	input := filepath.Join(dir, "synthetic.csv")
	table := filepath.Join(dir, "table")
	study := filepath.Join(dir, "study")
	if os.Mkdir(table, 0700) != nil || os.Mkdir(study, 0700) != nil || os.WriteFile(input, []byte(installationCSV), 0600) != nil {
		return errors.New("cannot prepare calculation check")
	}
	ctx := context.Background()
	raw := e.Run(ctx, q, input, "", table)
	if raw.Error != nil || raw.Table == nil || raw.Table.Rows != 7 {
		return errors.New("synthetic table check failed")
	}
	q.Action = "run"
	q.Recipe = Map{
		"method": "welch@1.0.2", "response": "level", "group": "arm",
		"design":   Map{"kind": "independent", "unitKey": "sample", "allocation": "specimen", "independent": true},
		"contrast": []string{"B", "A"}, "alternative": "two-sided", "confidence": "0.95",
		"where": []Map{}, "missing": "stop", "floatReview": true,
	}
	out := e.Run(ctx, q, filepath.Join(table, "table.parquet"), "", study)
	if out.Error != nil {
		return errors.New("synthetic calculation unavailable")
	}
	if !installationAnswer(out.Result) {
		return errors.New("synthetic Welch result disagrees with the reference")
	}
	return nil
}

// Hand-checkable group means and sample variances give a difference
// of 2 and exactly 5 df. The remaining values come from the independent
// R reference for these groups in tests/science/reference.tsv.
func installationAnswer(r *Result) bool {
	if r == nil || r.Counts != (Counts{Total: 7, Selected: 7, Used: 7}) {
		return false
	}
	a := r.Estimates
	groups, _ := a["groups"].(Map)
	gA, _ := groups["A"].(Map)
	gB, _ := groups["B"].(Map)
	interval, _ := a["interval"].([]any)
	closeTo := func(v any, expected float64) bool {
		x, ok := v.(float64)
		return ok && math.Abs(x-expected) <= 1e-12+1e-10*math.Abs(expected)
	}
	return a["direction"] == "B minus A" && a["unit"] == "mg/L" && a["estimate"] == 2.0 && a["df"] == 5.0 &&
		a["alternative"] == "two-sided" && a["confidence"] == 0.95 && a["null"] == 0.0 &&
		len(groups) == 2 && gA["n"] == 3.0 && gA["mean"] == 11.0 && gA["variance"] == 1.0 &&
		gB["n"] == 4.0 && gB["mean"] == 13.0 && gB["variance"] == 2.0 &&
		closeTo(a["statistic"], 2.1908902300206643) && closeTo(a["se"], 0.9128709291752769) &&
		closeTo(a["p"], 0.080006858958393059) && len(interval) == 2 &&
		closeTo(interval[0], -0.34660942881841106) && closeTo(interval[1], 4.3466094288184109)
}
