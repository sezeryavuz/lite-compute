// SPDX-License-Identifier: Apache-2.0
package api

import (
	"math"
	"regexp"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A grant for an aggregate does not authorize access to row labels, group
// names, arbitrary nested output, model diagnostics or user-defined text.
var (
	fractionText    = regexp.MustCompile("^-?[0-9]{1,128}/[1-9][0-9]{0,127}$")
	measurementText = regexp.MustCompile("^-?[0-9]{1,128}[.][0-9]{6}$")
	symbolText      = regexp.MustCompile("^[-a-zA-Zµμ°%0-9/.*^_()]{1,96}$")
)

func safeSymbol(v any) bool {
	text, ok := v.(string)
	return ok && symbolText.MatchString(text)
}
func rational(v any) bool {
	text, ok := v.(string)
	return ok && fractionText.MatchString(text)
}
func aggregate(v any) bool {
	switch x := v.(type) {
	case float64:
		return !math.IsNaN(x) && !math.IsInf(x, 0)
	case int, int64:
		return true
	}
	return false
}
func safeStatistic(name string, v any) bool {
	if v == nil {
		return true
	}
	switch name {
	case "unit":
		return safeSymbol(v)
	case "slope", "intercept":
		obj, ok := v.(Map)
		if !ok || len(obj) != 3 || !rational(obj["value"]) || !safeSymbol(obj["unit"]) {
			return false
		}
		text, ok := obj["display"].(string)
		return ok && measurementText.MatchString(text)
	case "interval":
		bounds, ok := v.([]any)
		return ok && len(bounds) == 2 && aggregate(bounds[0]) && (aggregate(bounds[1]) || bounds[1] == "infinite")
	case "mean", "sum", "sse", "r2":
		return aggregate(v) || rational(v)
	case "estimate":
		return aggregate(v) || v == "infinite"
	default:
		return aggregate(v)
	}
}

func summaryEstimates(r Run) Map {
	out := Map{}
	for _, k := range []string{
		"slope", "intercept", "n", "mean", "sum", "sse", "r2", "adjustedR2", "rmse", "residualDf", "residualSD",
		"unit", "estimate", "statistic", "se", "df", "df1", "df2", "p", "interval", "etaSquared", "events",
		"denominator", "records", "duplicates", "distinctUnits", "eligible", "unknown", "size", "value",
	} {
		if v, ok := r.Result.Estimates[k]; ok && safeStatistic(k, v) {
			out[k] = v
		}
	}
	// Earlier result records omitted Cramér's V and log tails. Preserve
	// their summary bytes only when the original digest binds this shape.
	if previous := r.Result.Hashes["summary"]; previous != "" && previous == Digest(out) {
		return out
	}
	for _, k := range []string{"cramerV", "logP"} {
		if v, ok := r.Result.Estimates[k]; ok && aggregate(v) {
			out[k] = v
		}
	}
	return out
}
