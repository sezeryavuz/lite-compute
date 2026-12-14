// SPDX-License-Identifier: Apache-2.0
package api

import (
	"maps"
	"slices"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestExecutionObservation(t *testing.T) {
	base := Map{"os": "linux", "arch": "amd64", "runtime": Map{"blas": "OpenBLAS", "lapack": "OpenBLAS"}, "build": "one"}
	initial := Digest(base)
	first := observedEnvironment(base, []string{"Haswell", "Haswell"})
	second := observedEnvironment(base, []string{"SkylakeX", "SkylakeX"})
	unknown := observedEnvironment(base, []string{})
	if Digest(base) != initial || Digest(observedEnvironment(base, nil)) != initial ||
		Digest(first) == Digest(second) || Digest(unknown) == initial {
		t.Fatal("runtime facts missing or leaked between jobs")
	}
	for _, env := range []Map{base, first, second, unknown} {
		current := Digest(env)
		var stored Map
		if Decode(Canon(env), &stored) != nil || !validTargets(stored, "csv") {
			t.Fatal("unreadable observation")
		}
		p := reviewEnvironment(base, stored, "csv", Map{"cache": false})
		if p["environmentChanged"] != false || p["blasPending"] != true || p["cache"] != false || current != Digest(stored) {
			t.Fatal("preview misidentified installation change or mutated reference")
		}
		replacement := maps.Clone(base)
		replacement["build"] = "two"
		if reviewEnvironment(replacement, stored, "csv", Map{})["environmentChanged"] != true {
			t.Fatal("preview hid build change")
		}
	}
	if reviewEnvironment(base, base, "csv@1.0.0", Map{})["blasPending"] != nil {
		t.Fatal("exact path requested numerical worker")
	}
	darwin := Map{"os": "darwin", "runtime": Map{"blas": "Accelerate", "lapack": "Accelerate"}}
	if reviewEnvironment(darwin, first, "csv", Map{})["blasPending"] != nil {
		t.Fatal("inapplicable target check")
	}
	hashes := map[string]string{"core": Digest("synthetic")}
	ref := Reference{Environment: Digest(first), Hashes: hashes}
	r := Run{Environment: second, Result: Result{Hashes: hashes}}
	report := verify(ref, r, nil)
	if report["state"] != "exact match" || report["first"] != "environment" || report["environmentChanged"] != true || !slices.Equal(report["differences"].([]string), []string{"environment"}) {
		t.Fatal(report)
	}
	if !slices.Equal(report["environmentDigests"].([]string), []string{Digest(first), Digest(second)}) {
		t.Fatal("environment identifiers out of order")
	}
	r.Environment = first
	report = verify(ref, r, nil)
	if report["environmentChanged"] != false || report["environmentDigests"] != nil {
		t.Fatal("same report differed")
	}
}

func TestRejectInvalidTargets(t *testing.T) {
	env := Map{"os": "linux", "arch": "amd64", "runtime": Map{"blas": "OpenBLAS", "lapack": "OpenBLAS"}}
	for _, bad := range []any{nil, false, Map{}, "Haswell", []any{"Haswell"}, []any{"Haswell", "Haswell", "Haswell"}, []any{"haswell", "Haswell"}, []any{"Haswell", "PrivateTestValue"}, []any{true, "Haswell"}, []any{"Haswell", nil}} {
		env["blasTargets"] = bad
		if validTargets(env, "parquet") {
			t.Fatal("unrecognized runtime label")
		}
	}
	env["blasTargets"] = []any{"Haswell", "SkylakeX"}
	if !validTargets(env, "parquet") || validTargets(env, "csv@1.0.0") {
		t.Fatal("format mismatch")
	}
	env["arch"] = "arm64"
	if validTargets(env, "parquet") {
		t.Fatal("unexpected architecture")
	}
	env["arch"] = "amd64"
	env["os"] = "darwin"
	if validTargets(env, "parquet") {
		t.Fatal("unexpected platform")
	}
	env["os"] = "linux"
	env["runtime"] = Map{"blas": "Accelerate", "lapack": "OpenBLAS"}
	if validTargets(env, "parquet") {
		t.Fatal("unexpected library")
	}
}
