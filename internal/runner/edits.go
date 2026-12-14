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
	Alignment string          `json:"alignment"`
	Changed   int64           `json:"changed"`
	Truncated bool            `json:"truncated"`
	Skipped   []skippedColumn `json:"skipped"`
	Edits     []rowEdit       `json:"edits"`
}

// The response crosses the worker boundary. Only admit bounded, typed
// changes from the supplied row domains. Recompute which columns could
// be compared without a cast, category remapping or unit conversion.
func validChanges(q Request, r *Result) bool {
	key, _ := q.Recipe["key"].(string)
	left, _ := q.Recipe["leftRows"].(int)
	right, _ := q.Recipe["rightRows"].(int)
	if q.Right == nil || min(left, right) < 1 || max(left, right) > q.Limits.Rows || r.Counts != (Counts{}) ||
		len(r.Warnings)+len(r.Diagnostics) != 0 || len(r.Hashes) != 1 || r.Hashes["used"] != Digest([]any{}) {
		return false
	}
	var c rowChanges
	if Decode(Canon(r.Estimates), &c) != nil || len(r.Estimates) != 6 || c.Skipped == nil || c.Edits == nil || len(c.Edits) > 64 ||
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
	col, usable := allowed[key]
	// Both endpoints independently enforce exact key eligibility. Unknown
	// or repeated values within a file are checked by the bounded worker.
	unverified := q.Recipe["unsafeKey"] == true || col.Type == "float64" || col.Unit == "mixed"
	for _, field := range []Column{col, others[key]} {
		for _, reason := range field.NullReasons {
			if reason == "left_censored" || reason == "right_censored" {
				unverified = true
			}
		}
	}
	switch c.Alignment {
	case "unique":
		if key == "" || !usable || unverified || c.Key == nil || *c.Key != key {
			return false
		}
	case "ordinal":
		if key != "" || c.Key != nil {
			return false
		}
	case "incompatible":
		if key == "" || usable || c.Key != nil {
			return false
		}
	case "non_unique", "unverified":
		if key == "" || !usable || unverified != (c.Alignment == "unverified") || c.Key != nil {
			return false
		}
	default:
		return false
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
			if !ok || a == nil || b == nil || c.Key == nil && *a != *b || c.Key != nil && e.Column == *c.Key ||
				!validField(col, e.Before, e.BeforeClipped) || !validField(others[e.Column], e.After, e.AfterClipped) ||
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
