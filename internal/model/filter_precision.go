// SPDX-License-Identifier: Apache-2.0
package model

import (
	"math/big"
	"regexp"
	"strconv"
)

// Keep the grammar and bounds of a numeric analysis filter. Invalid
// tokens, overflow and underflow retain the reader's own diagnostics.
var thresholdSyntax = regexp.MustCompile(`^[+-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]{1,3})?$`)

// Preparation compares decimal literals with the shortest round-trip
// decimal of the stored number. Binary64 has the same order on these
// decimals. A threshold in between can round across a record, even
// when every measurement in the file is exactly representable.
func movesThreshold(value any) bool {
	s, ok := value.(string)
	if !ok || len(s) > 128 || !thresholdSyntax.MatchString(s) {
		return false
	}
	f, e := strconv.ParseFloat(s, 64)
	if e != nil || f == 0 {
		return false
	}
	shortest := strconv.FormatFloat(f, 'g', -1, 64)
	if s == shortest {
		return false
	}
	given, ok := new(big.Rat).SetString(s)
	represented, valid := new(big.Rat).SetString(shortest)
	return !ok || !valid || given.Cmp(represented) != 0
}

// CheckThresholds is also used for saved recipes. It needs the schema
// of the final table, including filters on fields outside the projection.
// Nothing is rounded in the recipe and no input file is opened.
func CheckThresholds(schema Schema, recipe Map) *Fault {
	where, _ := recipe["where"].([]any)
	if schema.Format == "csv@1.0.0" || len(where) == 0 || len(where) > 32 {
		return nil
	}
	fields := make(map[string]bool)
	for _, c := range schema.Columns {
		if c.Type == "float64" {
			fields[c.ID] = true
		}
	}
	for _, item := range where {
		rule, _ := item.(Map)
		key, _ := rule["column"].(string)
		if !fields[key] {
			continue
		}
		var moved bool
		switch rule["op"] {
		case "lt", "le", "ge", "gt", "eq", "ne":
			moved = movesThreshold(rule["value"])
		case "between":
			bounds, _ := rule["bounds"].([]any)
			moved = len(bounds) == 2 && (movesThreshold(bounds[0]) || movesThreshold(bounds[1]))
		}
		if moved {
			return &Fault{Code: "FILTER_PRECISION", Column: key, Message: "This threshold changes when converted to binary64. Choose a reviewed limit or use an exact decimal column and check the selected rows."}
		}
	}
	return nil
}
