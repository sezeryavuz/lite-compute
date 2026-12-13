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
	run := Run{Environment: Map{"os": "alpha"}, Recipe: Map{"method": "welch@1.0.1"}, Result: Result{Estimates: e, Hashes: h}}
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
	rows := Map{"changed": 1., "failed": 0.}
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
