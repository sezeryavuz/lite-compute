// SPDX-License-Identifier: Apache-2.0
package api

import (
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestSummaryRejectsNestedLabels(t *testing.T) {
	sensitive := Map{"record": 2., "name": "Restricted group"}
	exact := Map{"value": "-1/2", "display": "-0.500000", "unit": "m/s"}
	bad := Map{"value": "1/2", "display": "0.500000", "unit": "m", "extra": sensitive}
	r := Run{Result: Result{Estimates: Map{
		"slope": exact, "intercept": bad, "groups": sensitive, "value": sensitive, "estimate": sensitive,
		"sum": sensitive, "interval": []any{1., sensitive}, "n": []any{sensitive}, "p": "canary",
		"r2": "1/2", "sse": 0., "unit": "a label", "mean": "restricted", "df": 3.,
		"statistic": sensitive, "records": sensitive, "logP": sensitive, "cramerV": sensitive,
	}}}
	want := Map{"slope": exact, "r2": "1/2", "sse": 0., "df": 3.}
	if Digest(summaryEstimates(r)) != Digest(want) {
		t.Fatal("unexpected summary fields")
	}
	for _, bad := range []any{[]any{0., 1., 2.}, []any{0., "private"}, Map{"n": 3}, "raw"} {
		if safeStatistic("interval", bad) {
			t.Fatal("accepted unreviewed interval")
		}
	}
	for _, legal := range []any{[]any{0., "infinite"}, []any{-1., 1.}, nil} {
		if !safeStatistic("interval", legal) {
			t.Fatal("rejected reviewed interval")
		}
	}
}
func TestSummaryKeepsOlderRecord(t *testing.T) {
	old := Map{"statistic": .5, "df": 1., "unit": "1", "p": 1e-20}
	estimates := Map{"statistic": .5, "df": 1., "unit": "1", "p": 1e-20, "cramerV": .25, "logP": -46.051701859880914}
	r := Run{Result: Result{Estimates: estimates}}
	if Digest(summaryEstimates(r)) != Digest(estimates) {
		t.Fatal("new statistics lost")
	}
	r.Result.Hashes = map[string]string{"summary": Digest(old)}
	if Digest(summaryEstimates(r)) != Digest(old) {
		t.Fatal("older digest changed")
	}
	r.Result.Hashes["summary"] = Digest(Map{"df": 1.})
	if Digest(summaryEstimates(r)) != Digest(estimates) {
		t.Fatal("unrelated digest matched")
	}
}
