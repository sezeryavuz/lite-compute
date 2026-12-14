// SPDX-License-Identifier: Apache-2.0
package api

import . "github.com/sezeryavuz/lite-compute/internal/model"

const evaluationLimit = 1_000_000_000

// Counts cover the whole computation graph. Row exposures and storage
// reservations cover only the proposed steps, which read frozen tables.
// Keep the preview deterministic even if free disk changes before commit.
type prepareCost struct {
	MembershipBytes int64 `json:"membershipBytes"`
	Steps           int   `json:"steps"`
	Joins           int   `json:"joins"`
	Derived         int   `json:"derived"`
	Upstream        int64 `json:"upstream"`
	Evaluations     int64 `json:"evaluations"`
	RowsWritten     int64 `json:"rowsWritten"`
	PeakRows        int   `json:"peakRows"`
	PeakColumns     int   `json:"peakColumns"`
	SavedBytes      int64 `json:"savedBytes"`
	ScratchBytes    int64 `json:"scratchBytes"`
}

func (b *prepareCost) add(op string) *Fault {
	b.Steps++
	switch op {
	case "join":
		b.Joins++
	case "derive":
		b.Derived++
	}
	if b.Steps > 32 || b.Joins > 2 || b.Derived > 16 {
		return Fail("STEP_LIMIT", "Review all upstream steps, joins and derived columns.")
	}
	return nil
}

func (b *prepareCost) charge(work int64) *Fault {
	if work < 1 || work > evaluationLimit-b.Evaluations {
		return Fail("EVALUATION_LIMIT", "The recipe, including both inputs, exceeds one billion scalar evaluations. Reduce rows, expressions or steps.")
	}
	b.Evaluations += work
	return nil
}

func reportedCost(t Table) int64 {
	n, ok := t.Quality["evaluations"].(float64)
	if !ok || n < 1 || n != float64(int64(n)) {
		return 0
	}
	return int64(n)
}

func (b *prepareCost) inherit(branches ...graph) *Fault {
	seen := map[string]bool{}
	bad := Fail("CORRUPT", "Review the source transformation history.")
	for _, g := range branches {
		for _, n := range g {
			if seen[n.ID] || n.Transform == nil {
				continue
			}
			seen[n.ID] = true
			steps, ok := n.Transform["steps"].([]any)
			if !ok || len(steps) == 0 {
				return bad
			}
			for _, raw := range steps {
				step, ok := raw.(Map)
				if !ok {
					return bad
				}
				op, ok := step["op"].(string)
				if !ok {
					return bad
				}
				if e := b.add(op); e != nil {
					return e
				}
			}
			work := reportedCost(n.Table)
			if work == 0 {
				return bad
			}
			if e := b.charge(work); e != nil {
				return e
			}
		}
	}
	b.Upstream = b.Evaluations
	return nil
}

// A filter, inner join or pivot may keep every row. Use the full count
// until the output is saved, when its actual cardinality becomes known.
func (b *prepareCost) propose(l Limits, left, right Table, steps []Map, inputBytes int64) *Fault {
	rows, width := left.Rows, len(left.Schema.Columns)
	b.PeakColumns = max(width, len(right.Schema.Columns))
	b.PeakRows = max(rows, right.Rows)
	joined := false
	invalid := Fail("RECIPE", "Check the selected keys and columns for this step.")
	coupling := Fail("JOIN_INPUT", "Supply a lookup version only when joining tables.")
	capacity := func() *Fault {
		if rows < 1 || rows > l.Rows {
			return Fail("ROWS", "An intermediate table may exceed the row limit. Freeze a reducing filter first.")
		}
		if width < 1 || width > l.Columns {
			return Fail("COLUMNS", "An intermediate table exceeds the column limit. Select fewer columns.")
		}
		return nil
	}
	if e := capacity(); e != nil {
		return e
	}
	for _, step := range steps {
		op, _ := step["op"].(string)
		if e := b.add(op); e != nil {
			return e
		}
		for _, kind := range changesFor(op) {
			n := rows
			if kind == "rightUnmatched" {
				n = right.Rows
			}
			b.MembershipBytes += int64(maskSize(n))
		}
		before, cost := rows, 1
		cols, _ := step["columns"].([]any)
		keys, listed := step["keys"].([]any)
		switch op {
		case "derive", "filter":
			count, e := packExpression(step)
			if e != nil {
				return e
			}
			cost = count
			if op == "derive" {
				width++
			}
		case "project":
			if len(cols) < 1 || len(cols) > width {
				return invalid
			}
			width = len(cols)
		case "sort":
			if len(keys) < 1 || len(keys) > width {
				return invalid
			}
		case "rename", "convert", "cast", "recode":
		case "join":
			if right.Rows == 0 {
				return coupling
			}
			mapping, _ := step["keys"].(Map)
			count := len(mapping)
			if count < 1 || count > min(width, len(right.Schema.Columns)) {
				return invalid
			}
			if (step["cardinality"] != "1:1" && step["cardinality"] != "m:1") || (step["how"] != "inner" && step["how"] != "left") {
				return Fail("JOIN_TYPE", "Choose a one-to-one or many-to-one left or inner join.")
			}
			joined = true
			width += len(right.Schema.Columns) - count
			cost = width
		case "group":
			spec, _ := step["aggregates"].([]any)
			if !listed || len(keys) > min(4, width) || len(spec) < 1 || len(spec) > 32 {
				return invalid
			}
			width = len(spec) + len(keys)
			cost = width
			rows = min(rows, 10000)
			if len(keys) == 0 {
				rows = 1
			}
		case "long":
			if len(cols) < 1 || len(cols) > width {
				return invalid
			}
			width = width - len(cols) + 2
			cost = len(cols)
			rows *= cost
		case "wide":
			levels, _ := step["levels"].([]any)
			if len(levels) < 1 || len(levels) > 128 {
				return Fail("PIVOT_LIMIT", "Choose one to 128 distinct output levels.")
			}
			if len(keys) < 1 || len(keys) > width {
				return invalid
			}
			width = len(keys) + len(levels)
			cost = len(levels)
		default:
			return Fail("TRANSFORM", "Use a supported typed operation.")
		}
		if e := capacity(); e != nil {
			return e
		}
		if e := b.charge(int64(before) * int64(cost)); e != nil {
			return e
		}
		b.PeakRows = max(b.PeakRows, rows)
		b.PeakColumns = max(b.PeakColumns, width)
		b.RowsWritten += int64(rows)
	}
	if joined != (right.Rows > 0) {
		return coupling
	}
	// Include a row ordinal, a lineage allowance and a slot per cell.
	// The output cap and the full scratch reservation remain hard limits
	// for variable-width values, long ancestry and database spills.
	slots := int64(rows) * (24 + 8*int64(width))
	b.SavedBytes = min(l.Scratch, l.Expanded, 4*MiB+max(8*inputBytes, slots))
	b.ScratchBytes = l.Scratch
	return nil
}
