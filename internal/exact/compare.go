// SPDX-License-Identifier: Apache-2.0
package exact

import (
	"io"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Compare uses the same fixed-point parser as the fit. Display values without
// rounding or the original lexeme's optional padding. A row number is a source
// position, never an inferred participant identifier.
func Compare(q Request, left, right io.Reader) Output {
	if q.Right == nil || q.Action != "compare" {
		return Output{Error: Fail("EXACT_SCHEMA", "Supply two exact schemas.")}
	}
	a, _, e := parse(left, q.Schema)
	if e != nil {
		return Output{Error: e}
	}
	b, _, e := parse(right, *q.Right)
	if e != nil {
		return Output{Error: e}
	}
	value := func(n int64) any {
		if n == absent {
			return nil
		}
		return strings.TrimRight(strings.TrimRight(scaled(n).FloatString(6), "0"), ".")
	}
	edits := []Map{}
	skipped := []Map{}
	for j := range min(len(a.cols), len(b.cols)) {
		if a.cols[j].Unit != b.cols[j].Unit {
			skipped = append(skipped, Map{"column": a.cols[j].ID, "reason": "unit"})
		}
	}
	changed := 0
	for i := range max(len(a.rows), len(b.rows)) {
		if i >= len(a.rows) || i >= len(b.rows) {
			changed++
			if len(edits) >= 64 {
				continue
			}
			var x, y any
			kind := "added"
			if i < len(a.rows) {
				kind = "removed"
				x = i + 1
			} else {
				y = i + 1
			}
			edits = append(edits, Map{"record": x, "otherRecord": y, "column": "ordinal", "operation": kind, "before": x, "after": y})
			continue
		}
		// The exact contract assigns IDs by position. Compare only shared
		// columns. Added or removed columns appear in the schema difference.
		for j := range min(len(a.cols), len(b.cols)) {
			if a.cols[j].Unit != b.cols[j].Unit {
				continue
			}
			x, y := a.rows[i][j], b.rows[i][j]
			if x == y {
				continue
			}
			changed++
			if len(edits) < 64 {
				edits = append(edits, Map{"record": i + 1, "otherRecord": i + 1, "column": a.cols[j].ID, "before": value(x), "after": value(y)})
			}
		}
	}
	return Output{Result: &Result{
		Hashes:    map[string]string{"used": Digest([]any{})},
		Estimates: Map{"key": nil, "alignment": "ordinal", "skipped": skipped, "edits": edits, "changed": changed, "truncated": changed > len(edits)},
	}}
}
