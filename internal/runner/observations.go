// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"math"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func linkedOrdinals(ids []int, inputs []int, side int) bool {
	if len(ids) == 0 {
		return true
	}
	if side >= len(inputs) || len(ids) > 8192 {
		return false
	}
	prev := 0
	for _, id := range ids {
		if id <= prev || id > inputs[side] {
			return false
		}
		prev = id
	}
	return true
}

var utcOffset = regexp.MustCompile("^(Z|[+-](0[0-9]|1[0-9]|2[0-3]):[0-5][0-9])$")

var recordDecimal = regexp.MustCompile("^-?(0|[1-9][0-9]{0,37})([.][0-9]{1,38})?$")

// General tables keep the declared scale in DECIMAL(38,s). Exact CSV
// stores integer millionths and displays only significant fractional
// places. Neither reader emits a sign on zero or exponent notation.
func validDecimalField(s string, scale int, exact bool) bool {
	if !recordDecimal.MatchString(s) {
		return false
	}
	integral, fraction, _ := strings.Cut(strings.TrimPrefix(s, "-"), ".")
	if integral == "0" && s[0] == '-' && strings.Trim(fraction, "0") == "" {
		return false
	}
	if exact {
		return len(integral) <= 9 && len(fraction) <= 6 && !strings.HasSuffix(fraction, "0")
	}
	return len(fraction) == scale && len(strings.TrimPrefix(integral, "0"))+scale <= 38
}

func validField(c Column, v any, clipped, exact bool) bool {
	if v == nil {
		return !clipped
	}
	s, text := v.(string)
	if clipped {
		return text && utf8.RuneCountInString(s) == 256 && (c.Type == "text" || c.Type == "id" || c.Type == "category" || c.Type == "ordered")
	}
	switch c.Type {
	case "float64":
		x, ok := v.(float64)
		return ok && !math.IsNaN(x) && !math.IsInf(x, 0)
	case "bool":
		_, ok := v.(bool)
		return ok
	case "date":
		_, e := time.Parse(time.DateOnly, s)
		return e == nil
	case "timestamp":
		// A stored instant is UTC with microsecond resolution. A
		// non-UTC source offset belongs only in the record annotation.
		const whole = "2006-01-02T15:04:05-07:00"
		const fractional = "2006-01-02T15:04:05.000000-07:00"
		if len(s) != len(whole) && len(s) != len(fractional) {
			return false
		}
		stamp, e := time.Parse(time.RFC3339Nano, s)
		if e != nil || stamp.Year() < 1 {
			return false
		}
		layout := whole
		if stamp.Nanosecond() != 0 {
			layout = fractional
		}
		return stamp.UTC().Format(layout) == s
	case "int64":
		i, e := strconv.ParseInt(s, 10, 64)
		return e == nil && s == strconv.FormatInt(i, 10)
	case "decimal":
		return text && validDecimalField(s, c.Scale, exact)
	case "category", "ordered", "text", "id":
		return text && utf8.RuneCountInString(s) <= 256
	}
	return false
}

func validRecords(q Request, o Output) bool {
	// The saved row count and provenance were fixed at import. Lowering
	// limits for new tables does not renumber or truncate retained records.
	ceiling := Profiles[q.Limits.Profile]
	w := q.Window
	if w == nil || o.Table != nil || o.Result != nil || o.Comparison != nil || o.Inspection != nil || o.Error != nil ||
		w.Offset < 0 || w.Total < 1 || w.Total > ceiling.Rows || w.Limit < 1 || w.Limit > 200 || len(w.Inputs) > 2 ||
		len(o.Records.Items) < 1 || len(o.Records.Items) > min(w.Limit, w.Total-w.Offset) {
		return false
	}
	for i, row := range o.Records.Items {
		if row.Ordinal != w.Offset+i+1 || len(row.Values) != len(q.Schema.Columns) || !linkedOrdinals(row.Clipped, []int{len(row.Values)}, 0) {
			return false
		}
		next := 0
		for j, v := range row.Values {
			clipped := next < len(row.Clipped) && row.Clipped[next] == j+1
			if !validField(q.Schema.Columns[j], v, clipped, q.Schema.Format == "csv@1.0.0") {
				return false
			}
			if clipped {
				next++
			}
		}
		previous := 0
		for _, missing := range row.Missing {
			if missing.Column <= previous || missing.Column > len(row.Values) || row.Values[missing.Column-1] != nil ||
				!slices.Contains([]string{"absent", "null", "blank", "sentinel"}, missing.Kind) ||
				!slices.Contains([]string{"absent", "null", "blank", "sentinel", "structural", "not_applicable", "failed_measurement", "left_censored", "right_censored"}, missing.Reason) {
				return false
			}
			previous = missing.Column
		}
		for k, offset := range row.Offsets {
			index := slices.IndexFunc(q.Schema.Columns, func(c Column) bool { return c.ID == k && c.Type == "timestamp" })
			if !utcOffset.MatchString(offset) || offset == "-00:00" || index < 0 || row.Values[index] == nil {
				return false
			}
		}
		if len(w.Inputs) > 0 && !w.Linked && (len(row.Offsets) > 0 || len(row.Missing) > 0) {
			return false
		}
		if len(w.Inputs) == 0 {
			if len(row.Span) != 2 || row.Span[0] < 1 || row.Span[1] < row.Span[0] || int64(row.Span[1]) > ceiling.Source {
				return false
			}
		} else if len(row.Span) > 0 {
			return false
		}
		if !w.Linked {
			if len(row.Left)+len(row.Right)+len(row.Groups) != 0 {
				return false
			}
			continue
		}
		if len(row.Left)+len(row.Groups) == 0 || !linkedOrdinals(row.Left, w.Inputs, 0) || !linkedOrdinals(row.Right, w.Inputs, 1) || len(row.Groups) > 128 {
			return false
		}
		for _, g := range row.Groups {
			if g.Step < 1 || g.Step > 32 || g.Count < 1 || g.Count > ceiling.Rows || g.First < 1 || g.First > ceiling.Rows || !digestOK(g.Membership) || !digestOK(g.KeyDigest) {
				return false
			}
		}
	}
	return true
}
