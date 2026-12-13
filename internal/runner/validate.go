// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"math"
	"regexp"
	"slices"
	"strconv"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

var code = regexp.MustCompile("^[A-Z][A-Z0-9_]{0,80}$")
var columnID = regexp.MustCompile("^[A-Za-z][A-Za-z0-9_]{0,63}$")

func digestOK(s string) bool { return len(s) == 64 && strings.Trim(s, "0123456789abcdef") == "" }

// Partition boundaries are one-based inclusive ends in source order.
// The payload is measured before adding separators between complete rows.
func validPartitions(t *Table, limits Limits) bool {
	ends, ok := t.Quality["partitionEnds"].([]any)
	sizes, okSizes := t.Quality["partitionBytes"].([]any)
	if !ok || !okSizes || len(ends) == 0 || len(ends) != len(sizes) || len(ends) > t.Rows ||
		t.Quality["chunks"] != float64(len(ends)) {
		return false
	}
	var last, total float64
	for i, entry := range ends {
		n, valid := entry.(float64)
		size, sizeOK := sizes[i].(float64)
		if !valid || !sizeOK || n != math.Trunc(n) || size != math.Trunc(size) ||
			n <= last || n-last > 8192 || size < n-last || size > 8*MiB {
			return false
		}
		// A short partition is only legal if the first row of the following
		// partition would overflow it. The whole next payload must do so too.
		if i > 0 {
			start := 0.0
			if i > 1 {
				start = ends[i-2].(float64)
			}
			if last-start < 8192 && sizes[i-1].(float64)+size <= 8*MiB {
				return false
			}
		}
		last = n
		total += size
	}
	return last == float64(t.Rows) && total == t.Quality["decoded"] && total <= float64(limits.Expanded)
}

// Treat all child data as untrusted, even when the executable is verified.
func validOutput(q Request, o Output) bool {
	if o.Records != nil {
		return q.Action == "records" && validRecords(q, o)
	}
	if q.Action == "records" && o.Error == nil {
		return false
	}
	if o.Inspection != nil {
		p := o.Inspection
		if q.Action != "inspect" || o.Error != nil || o.Result != nil || o.Table != nil || o.Comparison != nil || p.Proposal.Format != q.Schema.Format || len(p.Sample) < 1 || len(p.Sample) > 12 || p.Proposal.FloatReview || p.Proposal.MissingKeys {
			return false
		}
		if len(p.Proposal.Columns) == 0 || len(p.Proposal.Columns) > q.Limits.Columns {
			return false
		}
		seen := map[string]bool{}
		for i, c := range p.Proposal.Columns {
			if c.ID != "c"+strconv.Itoa(i+1) || len(c.Name) < 1 || len(c.Name) > 256 || seen[c.Name] || c.Unit != "" || len(c.Nulls) != 0 || len(c.NullReasons) != 0 || len(c.Levels) != 0 || c.Reference != "" || c.Scale < 0 || c.Scale > 38 ||
				!slices.Contains([]string{"int64", "decimal", "text", "id", "timestamp", "date", "bool"}, c.Type) {
				return false
			}
			seen[c.Name] = true
		}
		for _, row := range p.Sample {
			if len(row) != len(seen) {
				return false
			}
			for _, v := range row {
				if s, ok := v.(string); v != nil && (!ok || len(s) > 1028) {
					return false
				}
			}
		}
		return true
	}
	if q.Action == "inspect" && o.Error == nil {
		return false
	}
	if q.Action == "compare-diagnostics" {
		r := o.Comparison
		n, nOK := r["changed"].(float64)
		f, fOK := r["failed"].(float64)
		sample, sOK := r["sample"].([]any)
		return len(r) == 3 && o.Table == nil && o.Result == nil && o.Error == nil && nOK && fOK && n >= f && f >= 0 && n == math.Trunc(n) && f == math.Trunc(f) && sOK && len(sample) == min(64, int(n))
	}
	if o.Comparison != nil {
		return false
	}
	if o.Error != nil {
		if o.Result != nil || o.Table != nil || !code.MatchString(o.Error.Code) || len(o.Error.Message) > 512 ||
			len(o.Error.Records) > 64 || len(o.Error.Column) > 256 {
			return false
		}
		for _, n := range o.Error.Records {
			if n < 1 || n > q.Limits.Rows*8192+1 {
				return false
			}
		}
		return true
	}
	switch q.Action {
	case "probe", "stats-probe":
		return o.Table == nil && o.Result == nil
	case "validate", "transform":
		t := o.Table
		if t == nil || o.Result != nil || t.Rows < 1 || t.Rows > q.Limits.Rows || !digestOK(t.Typed) ||
			len(t.Sample) > min(t.Rows, 12) || len(t.Schema.Columns) == 0 || len(t.Schema.Columns) > q.Limits.Columns {
			return false
		}
		if q.Schema.Format != "csv@1.0.0" && (!validPartitions(t, q.Limits) || t.Quality["bufferMiB"] != float64(q.Limits.Buffer)) {
			return false
		}
		if q.Action == "validate" && Digest(t.Schema) != Digest(q.Schema) {
			return false
		}
		ids := map[string]bool{}
		for _, col := range t.Schema.Columns {
			if ids[col.ID] || !columnID.MatchString(col.ID) || len(col.Name) < 1 || len(col.Name) > 256 ||
				!slices.Contains([]string{"int64", "decimal", "float64", "date", "timestamp", "text", "id", "category", "ordered", "bool"}, col.Type) {
				return false
			}
			ids[col.ID] = true
		}
		for _, row := range t.Sample {
			if len(row) != len(ids) {
				return false
			}
			for _, x := range row {
				switch x.(type) {
				case nil, bool, float64, string:
				default:
					return false
				}
			}
		}
		return true
	}
	r := o.Result
	if r == nil || o.Table != nil || r.Counts.Total > q.Limits.Rows || r.Counts.Used < 0 ||
		r.Counts.Used > r.Counts.Selected || r.Counts.Selected > r.Counts.Total ||
		len(r.Diagnostics) > 40 || len(r.Warnings) > 1000 || !digestOK(r.Hashes["used"]) {
		return false
	}
	// A descriptive count can have an empty denominator after explicit
	// omissions. The selected observations still contribute to unknowns.
	emptyFrequency := q.Recipe["method"] == "frequency@1.0.0" &&
		q.Recipe["missing"] == "available_cases" && r.Counts.Selected > 0
	if q.Action == "compare" {
		return validChanges(q, r)
	}
	if r.Counts.Used == 0 && !emptyFrequency || !digestOK(r.Hashes["selected"]) {
		return false
	}
	for k, v := range r.Hashes {
		if !slices.Contains([]string{"typed", "used", "selected", "recipe", "core"}, k) || !digestOK(v) {
			return false
		}
	}
	for _, w := range r.Warnings {
		if !code.MatchString(w) {
			return false
		}
	}
	for _, d := range r.Diagnostics {
		if x, ok := d["record"]; ok {
			v, ok := x.(float64)
			if !ok || v != math.Trunc(v) || v < 1 || v > float64(r.Counts.Total) {
				return false
			}
		}
	}
	if q.Action == "stats" || q.Action == "run" && q.Schema.Format == "csv@1.0.0" {
		return len(r.Estimates) > 0 && digestOK(r.Hashes["core"])
	}
	return true
}
