// SPDX-License-Identifier: Apache-2.0
package verification

import (
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"math"
	"strconv"
	"strings"
)

// Diagnostic rows contain scalar fields and at most one vector of
// coordinates. The reader sees both files. The service sees only totals
// and a small sample, whose units and decisions it checks before storage.
func ValidDiagnostics(r, recipe Map, rows int) bool {
	n, nOK := r["changed"].(float64)
	f, fOK := r["failed"].(float64)
	sample, sOK := r["sample"].([]any)
	// A diagnostic can have up to 16 coordinates or a shorter set
	// of named fields. Allow room for metadata alongside the vector.
	if len(r) != 3 || !nOK || !fOK || !finite(n) || !finite(f) ||
		n < 1 || n > 32*float64(rows) || f < 0 || f > n || n != math.Trunc(n) || f != math.Trunc(f) ||
		!sOK || len(sample) != min(64, int(n)) {
		return false
	}
	report := ForRecipe(recipe)
	seen := make(map[string]bool, len(sample))
	failed := 0
	for _, raw := range sample {
		item, ok := raw.(Map)
		path, pathOK := item["path"].(string)
		within, decisionOK := item["within"].(bool)
		rule, ruleOK := item["rule"].(string)
		if !ok || !pathOK || !decisionOK || !ruleOK || len(path) > 256 || seen[path] {
			return false
		}
		seen[path] = true
		parts := strings.Split(path, "/")
		if len(parts) < 2 || len(parts) > 4 || parts[0] != "diagnostics" || !indexBelow(parts[1], rows) {
			return false
		}
		key := ""
		if len(parts) > 2 {
			key = parts[2]
			if !diagnosticField(key) ||
				(len(parts) == 4 && (key != "coordinates" || !indexBelow(parts[3], 16))) {
				return false
			}
		}
		if !within {
			failed++
		}
		if rule == "object keys" || rule == "exact type, shape and definedness" {
			if within || len(item) != 3 {
				return false
			}
			continue
		}
		ref, xOK := item["reference"].(float64)
		actual, yOK := item["observed"].(float64)
		if len(item) != 5 || key == "" || !xOK || !yOK || !finite(ref) || !finite(actual) || ref == actual {
			return false
		}
		decision, label := report.numeric("", key, ref, actual)
		if within != decision || rule != label {
			return false
		}
	}
	// A bounded sample always includes the first failed comparison.
	return (failed > 0) == (f > 0) && failed <= int(f) && int(f)-failed <= int(n)-len(sample)
}

func diagnosticField(key string) bool {
	switch key {
	case "record", "secondRecord", "group", "level", "input", "value", "logValue", "reason", "boundary",
		"x", "y", "coordinates", "outside", "extreme", "cumulative", "fitted", "fittedFromOrigin", "residual",
		"leverage", "cook", "influential", "normalQuantile":
		return true
	}
	return false
}

func indexBelow(s string, limit int) bool {
	n, err := strconv.Atoi(s)
	return err == nil && n >= 0 && n < limit && strconv.Itoa(n) == s
}
