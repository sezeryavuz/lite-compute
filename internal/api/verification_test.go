// SPDX-License-Identifier: Apache-2.0
package api

import (
	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"maps"
	"testing"
)

func TestVerificationRequiresCompleteEvidence(t *testing.T) {
	e := Map{"estimate": 2., "groups": Map{"A": Map{"n": 3.}}, "p": 1e-20}
	h := map[string]string{"core": Digest("bits"), "estimates": Digest(e), "diagnostics": Digest("rows")}
	run := Run{Environment: Map{"os": "alpha"}, Recipe: Map{"method": "welch@1.0.1"}, Result: Result{Estimates: e, Hashes: h, Counts: Counts{Total: 3, Selected: 3, Used: 3}}}
	reference := func() Reference {
		return Reference{Hashes: maps.Clone(h), Environment: Digest(Map{"os": "beta"}), Estimates: maps.Clone(e)}
	}
	check := func(ref Reference, detail Map, expected string) {
		t.Helper()
		report := verify(ref, run, detail)
		if report["state"] != expected || report["environmentChanged"] != true {
			t.Fatal(report)
		}
	}
	check(reference(), nil, "exact match")
	ref := reference()
	ref.Hashes["core"] = Digest("new bits")
	check(ref, nil, "different")
	ref.Estimates["estimate"] = 2.0000000001
	ref.Hashes["estimates"] = Digest(ref.Estimates)
	check(ref, nil, "within tolerance")
	ref.Summary = true
	check(ref, nil, "different")
	ref.Summary = false
	ref.Hashes["diagnostics"] = Digest("other rows")
	check(ref, nil, "different")
	check(ref, Map{"failed": 0.}, "different")
	check(ref, Map{"changed": 1., "failed": 0.}, "different")
	example := Map{"path": "diagnostics/2/normalQuantile", "within": true, "rule": "absolute plus relative", "reference": 0., "observed": 1e-13}
	rows := Map{"changed": 1., "failed": 0., "sample": []any{example}}
	example["path"] = "diagnostics/3/normalQuantile"
	check(ref, rows, "different")
	example["path"] = "diagnostics/2/normalQuantile"
	check(ref, rows, "within tolerance")
	check(ref, Map{"changed": 1., "failed": 1.}, "different")
	for _, key := range []string{"units", "recipe", "sourceValues", "used", "design", "warnings"} {
		ref.Hashes[key] = Digest("changed")
		check(ref, rows, "different")
		delete(ref.Hashes, key)
	}
	ref.Estimates["p"] = 1.01e-20
	ref.Hashes["estimates"] = Digest(ref.Estimates)
	check(ref, rows, "different")
	ref.Estimates["p"] = 1e-20
	ref.Hashes["estimates"] = Digest(ref.Estimates)
	run.Recipe["method"] = "ols1@1.0.0"
	check(ref, rows, "different")
}

func TestDistributionComparisonUnits(t *testing.T) {
	for _, tc := range []struct {
		family, operation string
		from, to          float64
		close             bool
	}{
		{"pois", "quantile", 1e10, 1e10 + 1, false},
		{"binom", "quantile", 49, 49.00000000000001, false},
		{"binom", "cdf", 1e-30, 2e-30, false},
		{"norm", "survival", 1e-20, 0, false},
		{"pois", "density", 1e-20, 1.01e-20, false},
		{"pois", "density", 1e-20, 1.0000001e-20, true},
		{"norm", "density", 2, 2 + 1e-12, true},
		{"norm", "quantile", 1e10, 1e10 + .5, true},
	} {
		recipe := Map{"method": "distribution@1.0.5", "operation": tc.operation, "distribution": tc.family}
		ref := Reference{Hashes: map[string]string{"core": Digest("old"), "estimates": Digest(tc.from)}, Estimates: Map{"values": []any{tc.from}}}
		r := Run{Recipe: recipe, Result: Result{Estimates: Map{"values": []any{tc.to}}, Hashes: map[string]string{"core": Digest("new"), "estimates": Digest(tc.to)}}}
		want := "different"
		if tc.close {
			want = "within tolerance"
		}
		if got := verify(ref, r, nil); got["state"] != want {
			t.Errorf("%s %s from %g to %g: got %v want %s", tc.family, tc.operation, tc.from, tc.to, got["state"], want)
		}
	}
}
