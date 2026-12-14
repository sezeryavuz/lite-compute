// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"slices"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type skippedColumn struct {
	Column string `json:"column"`
	Reason string `json:"reason"`
}

func skipReason(a, b Column) string {
	switch {
	case a.Type != b.Type || a.Scale != b.Scale:
		return "type"
	case a.Unit != b.Unit:
		return "unit"
	case !slices.Equal(a.Levels, b.Levels) || a.Reference != b.Reference:
		return "categories"
	}
	return ""
}

type rowEdit struct {
	Record        *int   `json:"record"`
	Other         *int   `json:"otherRecord"`
	Column        string `json:"column"`
	Operation     string `json:"operation,omitempty"`
	Before        any    `json:"before"`
	After         any    `json:"after"`
	BeforeClipped bool   `json:"beforeClipped,omitzero"`
	AfterClipped  bool   `json:"afterClipped,omitzero"`
}

type rowChanges struct {
	Key       *string         `json:"key"`
	Visit     *string         `json:"visit,omitzero"`
	Alignment string          `json:"alignment"`
	Changed   int64           `json:"changed"`
	Truncated bool            `json:"truncated"`
	Skipped   []skippedColumn `json:"skipped"`
	Edits     []rowEdit       `json:"edits"`
}

func validAlignment(q Request, c rowChanges, allowed, others map[string]Column) bool {
	key, _ := q.Recipe["key"].(string)
	raw, present := q.Recipe["visit"]
	visit, _ := raw.(string)
	if present && (key == "" || visit == "" || visit == key) {
		return false
	}
	if c.Alignment != "unit_visit" && c.Visit != nil {
		return false
	}
	if key == "" {
		return c.Alignment == "ordinal" && c.Key == nil
	}

	fields := []string{key}
	if present {
		fields = append(fields, visit)
	}
	// Both endpoints independently enforce exact key eligibility. Unknown
	// or repeated values within a file are checked by the bounded worker.
	unverified := q.Recipe["unsafeKey"] == true
	for _, name := range fields {
		col, usable := allowed[name]
		if !usable {
			return c.Alignment == "incompatible" && c.Key == nil
		}
		if col.Type == "float64" || col.Unit == "mixed" {
			unverified = true
		}
		for _, field := range []Column{col, others[name]} {
			for _, reason := range field.NullReasons {
				if reason == "left_censored" || reason == "right_censored" {
					unverified = true
				}
			}
		}
	}
	if unverified {
		return c.Alignment == "unverified" && c.Key == nil
	}
	if c.Key == nil {
		return c.Alignment == "non_unique"
	}
	if *c.Key != key {
		return false
	}
	if !present {
		return c.Alignment == "unique"
	}
	return c.Alignment == "unit_visit" && c.Visit != nil && *c.Visit == visit
}

// The response crosses the worker boundary. Only admit bounded, typed
// changes from the supplied row domains. Recompute which columns could
// be compared without a cast, category remapping or unit conversion.
func validChanges(q Request, r *Result) bool {
	left, _ := q.Recipe["leftRows"].(int)
	right, _ := q.Recipe["rightRows"].(int)
	if q.Right == nil || min(left, right) < 1 || max(left, right) > q.Limits.Rows || r.Counts != (Counts{}) ||
		len(r.Warnings)+len(r.Diagnostics) != 0 || len(r.Hashes) != 1 || r.Hashes["used"] != Digest([]any{}) {
		return false
	}
	var c rowChanges
	if Decode(Canon(r.Estimates), &c) != nil || c.Skipped == nil || c.Edits == nil || len(c.Edits) > 64 ||
		c.Changed < 0 || int64(len(c.Edits)) != min(c.Changed, 64) || c.Truncated != (c.Changed > 64) {
		return false
	}
	others := map[string]Column{}
	for _, col := range q.Right.Columns {
		others[col.ID] = col
	}
	allowed := map[string]Column{}
	var omitted []skippedColumn
	for _, col := range q.Schema.Columns {
		if other, ok := others[col.ID]; ok {
			if reason := skipReason(col, other); reason != "" {
				omitted = append(omitted, skippedColumn{col.ID, reason})
			} else {
				allowed[col.ID] = col
			}
		}
	}
	if !slices.Equal(omitted, c.Skipped) || c.Changed > int64(left+right)+int64(min(left, right))*int64(len(allowed)) {
		return false
	}
	if !validAlignment(q, c, allowed, others) {
		return false
	}
	// One source position cannot have two partners. A moved row is
	// always listed before any changes to that same observation.
	forward, reverse := map[int]int{}, map[int]int{}
	bind := func(index map[int]int, i, j int) bool {
		if n, ok := index[i]; ok {
			return n == j
		}
		index[i] = j
		return true
	}
	var prev [3]int
	rank := map[string]int{}
	for i, col := range q.Schema.Columns {
		rank[col.ID] = i + 1
	}
	for i, e := range c.Edits {
		a, b := e.Record, e.Other
		if a == nil && b == nil || a != nil && (*a < 1 || *a > left) || b != nil && (*b < 1 || *b > right) {
			return false
		}
		// Added records follow the reference rows in their current order.
		current := [3]int{left + 1, right + 1, 0}
		if a != nil {
			current[0] = *a
		}
		if b != nil {
			current[1] = *b
		}
		if a != nil && !bind(forward, *a, current[1]) || b != nil && !bind(reverse, *b, current[0]) {
			return false
		}
		if e.Operation != "" {
			if e.Column != "ordinal" || e.BeforeClipped || e.AfterClipped ||
				Digest(a) != Digest(e.Before) || Digest(b) != Digest(e.After) {
				return false
			}
			switch e.Operation {
			case "added":
				if a != nil || c.Key == nil && *b <= left {
					return false
				}
			case "removed":
				if b != nil || c.Key == nil && *a <= right {
					return false
				}
			case "moved":
				if a == nil || b == nil || *a == *b || c.Key == nil {
					return false
				}
			default:
				return false
			}
		} else {
			col, ok := allowed[e.Column]
			moved := a != nil && b != nil && *a != *b
			if !ok || a == nil || b == nil || moved && (c.Key == nil || prev[0] != *a || prev[1] != *b) ||
				c.Key != nil && e.Column == *c.Key || c.Visit != nil && e.Column == *c.Visit ||
				!validField(col, e.Before, e.BeforeClipped, q.Schema.Format == "csv@1.0.0") ||
				!validField(others[e.Column], e.After, e.AfterClipped, q.Right.Format == "csv@1.0.0") ||
				!e.BeforeClipped && !e.AfterClipped && Digest(e.Before) == Digest(e.After) {
				return false
			}
			current[2] = rank[e.Column]
		}
		if i > 0 && slices.Compare(prev[:], current[:]) >= 0 {
			return false
		}
		prev = current
	}
	// Reject missing fields even where the decoded zero value would be valid.
	return Digest(c) == Digest(r.Estimates)
}
