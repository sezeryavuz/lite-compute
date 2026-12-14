// SPDX-License-Identifier: Apache-2.0
// Package verification compares complete, unrounded results. It is not an
// independent scientific oracle. It cannot change limits based on an import.
package verification

import (
	"bufio"
	"errors"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"io"
	"maps"
	"math"
	"slices"
	"strconv"
	"strings"
	"unicode/utf8"
)

const (
	absolute = 1e-12
	relative = 1e-10
	tail     = 1e-8
	logLimit = 1e-6
)

func Policy() Map {
	return Map{
		"absolute": absolute, "relative": relative, "logTailBelow": tail, "absoluteLog": logLimit,
		"countCutoffs": "exact", "distributionProbabilities": "log tail",
		"signedZero": "normalized for JSON, exact core retains binary64 bits",
	}
}

// The name "value" is shared by measurements, integer cutoffs and
// probabilities. Select the unit from the validated job, never from
// the reference file or its declared comparison thresholds.
type comparisonUnit uint8

const (
	measurement comparisonUnit = iota
	count
	probability
)

func ForRecipe(recipe Map) Report {
	method, _ := recipe["method"].(string)
	unit := measurement
	if strings.HasPrefix(method, "distribution@") {
		family, _ := recipe["distribution"].(string)
		discrete := family == "binom" || family == "pois"
		switch recipe["operation"] {
		case "quantile":
			if discrete {
				unit = count
			}
		case "cdf", "survival":
			unit = probability
		case "density":
			if discrete {
				unit = probability
			}
		}
	}
	return Report{unit: unit}
}

// ReviewTransfer flags only historical, non-exact verdicts whose rules
// allowed a difference the current recipe would reject. It never rewrites
// either a recorded verdict or its original environment.
func ReviewTransfer(recipe, environment Map, state any) bool {
	if state != "within tolerance" {
		return false
	}
	rules, _ := environment["tolerances"].(Map)
	switch ForRecipe(recipe).unit {
	case count:
		return rules["countCutoffs"] != "exact"
	case probability:
		return rules["distributionProbabilities"] != "log tail"
	}
	return false
}

type Report struct {
	unit    comparisonUnit
	Changed int   `json:"changed"`
	Failed  int   `json:"failed"`
	Sample  []Map `json:"sample"`
}

func (r *Report) Compare(label string, a, b Map) { r.compare(label, "", "", a, b) }

func (r *Report) record(path string, ok bool, rule string) Map {
	r.Changed++
	if !ok {
		r.Failed++
	}
	if len(r.Sample) == 64 && (ok || r.Failed != 1) {
		return nil
	}
	if len(path) > 256 {
		path = path[:256]
		for !utf8.ValidString(path) {
			path = path[:len(path)-1]
		}
		path += "…"
	}
	item := Map{"path": path, "within": ok, "rule": rule}
	if len(r.Sample) == 64 {
		r.Sample[63] = item
	} else {
		r.Sample = append(r.Sample, item)
	}
	return item
}
func (r *Report) compare(path, parent, key string, a, b any) {
	switch x := a.(type) {
	case Map:
		if y, ok := b.(Map); ok && len(x) == len(y) {
			for _, k := range slices.Sorted(maps.Keys(x)) {
				v, exists := y[k]
				if !exists {
					r.record(path, false, "object keys")
					return
				}
				// Use JSON Pointer escaping, even for user-defined group labels.
				name := strings.ReplaceAll(strings.ReplaceAll(k, "~", "~0"), "/", "~1")
				r.compare(path+"/"+name, key, k, x[k], v)
			}
			return
		}
	case []any:
		if y, ok := b.([]any); ok && len(x) == len(y) {
			for i := range x {
				r.compare(path+"/"+strconv.Itoa(i), parent, key, x[i], y[i])
			}
			return
		}
	case float64:
		if y, ok := b.(float64); ok && finite(x) && finite(y) {
			if x == y {
				return
			}
			pass, rule := r.numeric(parent, key, x, y)
			if m := r.record(path, pass, rule); m != nil {
				m["reference"] = x
				m["observed"] = y
			}
			return
		}
	default:
		if a == b {
			return
		}
	}
	r.record(path, false, "exact type, shape and definedness")
}
func finite(v float64) bool { return !math.IsNaN(v) && !math.IsInf(v, 0) }
func logValue(x float64) float64 {
	fraction, exponent := math.Frexp(x)
	return math.Log(fraction) + float64(exponent)*math.Ln2
}
func (r *Report) numeric(parent, key string, x, y float64) (bool, string) {
	if key == "value" || key == "values" {
		switch r.unit {
		case count:
			return false, "exact count"
		case probability:
			key = "p"
		}
	}
	switch parent {
	case "parameters":
		return false, "exact parameter"
	case "groups", "rowMargins", "columnMargins", "missing":
		return false, "exact count"
	}
	switch key {
	case "p", "adjusted":
		if x <= 0 || y <= 0 || x > 1 || y > 1 {
			return false, "resolved positive probability"
		}
		if x < tail {
			return math.Abs(logValue(x)-logValue(y)) <= logLimit, "absolute log probability"
		}
	case "logP", "logValue", "logAdjusted":
		return math.Abs(x-y) <= logLimit, "absolute log probability"
	case "estimate", "statistic", "logAbsStatistic", "se", "interval", "df", "df1", "df2", "mean", "variance", "sd", "min", "max", "median", "mad", "iqr", "sum", "q1", "q3", "lowerFence", "upperFence", "quantiles", "skewness", "trimmedMeans", "dz", "d", "row", "column", "total", "expected", "pearsonResiduals", "standardized", "cramerV", "etaSquared", "omegaSquared", "sse", "tss", "r2", "adjustedR2", "rmse", "residualSD", "rawCondition", "scaledCondition", "orthogonality", "qrDifference", "fitted", "residual", "leverage", "cook", "normalQuantile", "value", "values":
	default:
		return false, "exact"
	}
	return math.Abs(x-y) <= absolute+relative*math.Abs(x), "absolute plus relative"
}

// Rows runs in the confined reader, never in the server process.
func Rows(a, b io.Reader, limit int, recipe Map) (Report, error) {
	r := ForRecipe(recipe)
	invalid := errors.New("invalid diagnostic rows")
	left, right := bufio.NewScanner(a), bufio.NewScanner(b)
	left.Buffer(nil, MiB)
	right.Buffer(nil, MiB)
	for i := 0; ; i++ {
		x, y := left.Scan(), right.Scan()
		if !x || !y {
			if x != y || left.Err() != nil || right.Err() != nil {
				return Report{}, invalid
			}
			return r, nil
		}
		var before, after Map
		if i >= limit || Decode(left.Bytes(), &before) != nil || Decode(right.Bytes(), &after) != nil || before == nil || after == nil {
			return Report{}, invalid
		}
		r.Compare("diagnostics/"+strconv.Itoa(i), before, after)
	}
}
