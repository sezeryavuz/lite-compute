// SPDX-License-Identifier: Apache-2.0
// Package exact implements the immutable csv@1.0.0 millionths contract.
package exact

import (
	"bytes"
	"encoding/csv"
	"io"
	"regexp"
	"strconv"
	"strings"
	"unicode/utf8"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

const million = 1000000
const absent int64 = -1 << 63

var plain = regexp.MustCompile("^[+-]?[0-9]{1,9}([.][0-9]{1,6})?$")

const factor = `[a-zA-Zµμ%0-9][a-zA-Zµμ%0-9._-]*(\^-?[1-9][0-9]?)?`

// Saved versions can always display their original labels in the source
// viewer. New imports and fits additionally require a dimensional check.
var storedUnit = regexp.MustCompile("^[a-zA-Zµμ%0-9][a-zA-Zµμ%0-9/.*^_-]{0,31}$")
var unit = regexp.MustCompile("^" + factor + "([*/]" + factor + ")*$")

func exactUnit(u string) bool {
	if utf8.RuneCountInString(u) > 32 || !unit.MatchString(u) {
		return false
	}
	// Keep absolute readings distinct from changes. A mixed column needs
	// an explicitly reviewed conversion in a general typed table first.
	for _, part := range strings.FieldsFunc(u, func(r rune) bool { return r == '/' || r == '*' }) {
		name, _, _ := strings.Cut(part, "^")
		if name == "mixed" || name == "K" && u != "K" {
			return false
		}
	}
	return true
}

func decimal(s string) (int64, bool) {
	if !plain.MatchString(s) {
		return 0, false
	}
	a, b, _ := strings.Cut(strings.TrimPrefix(strings.TrimPrefix(s, "+"), "-"), ".")
	n, e := strconv.ParseInt(a+(b + "000000")[:6], 10, 64)
	if s[0] == '-' {
		n = -n
	}
	return n, e == nil
}

type data struct {
	cols  []Column
	rows  [][]int64
	typed string
}

func at(code, msg, id string, n int) *Fault {
	problem := &Fault{Code: code, Message: msg, Column: id}
	if n > 0 {
		problem.Records = []int{n}
	} else {
		problem.Message = "CSV header. " + msg
	}
	return problem
}
func parse(r io.Reader, s Schema) (*data, *Table, *Fault) {
	return parseBounded(r, s, Profiles["laptop"])
}

func parseBounded(r io.Reader, s Schema, l Limits) (*data, *Table, *Fault) {
	raw, e := io.ReadAll(io.LimitReader(r, 8*MiB+1))
	if e != nil || len(raw) > 8*MiB {
		return nil, nil, Fail("SOURCE_SIZE", "Exact CSV is limited to 8 MiB.")
	}
	if s.Format != "csv@1.0.0" || len(s.Columns) > 16 || len(s.Columns) == 0 || s.MissingKeys || s.FloatReview || !utf8.Valid(raw) || bytes.HasPrefix(raw, []byte{0xef, 0xbb, 0xbf}) || bytes.Contains(raw, []byte{0}) {
		return nil, nil, Fail("EXACT_SCHEMA", "Use UTF-8 without a BOM and 1–16 decimal columns.")
	}
	if l.Columns > 0 && len(s.Columns) > l.Columns {
		return nil, nil, Fail("WIDTH", "Check the current column limit.")
	}
	d := &data{cols: s.Columns}
	t := &Table{Schema: s, Quality: Map{}}
	missing := make([]int, len(s.Columns))
	var typed [][]any
	for i := 0; len(raw) > 0; i++ {
		row, rest, lf := bytes.Cut(raw, []byte{'\n'})
		raw = rest
		if lf {
			row = bytes.TrimSuffix(row, []byte{'\r'})
		}
		if l.Rows > 0 && i > l.Rows {
			return nil, nil, Fail("ROWS", "Reduce the input to the current row limit.")
		}
		if i > 50000 || len(row) == 0 || len(row) > 65536 || bytes.IndexByte(row, '\r') >= 0 {
			return nil, nil, at("RECORD", "Check blank lines, line endings and exact limits.", "", i)
		}
		cr := csv.NewReader(bytes.NewReader(row))
		cr.FieldsPerRecord = len(s.Columns)
		fields, e := cr.Read()
		if e != nil {
			return nil, nil, at("CSV", "Check quoting and record width.", "", i)
		}
		nums := make([]int64, len(fields))
		values := make([]any, len(fields))
		seen := map[string]bool{}
		for j, v := range fields {
			c := s.Columns[j]
			if i == 0 {
				if c.ID != "c"+strconv.Itoa(j+1) || c.Name != v || v == "" || len(v) > 64 || seen[v] || c.Type != "decimal" || !storedUnit.MatchString(c.Unit) || len(c.Nulls) > 1 || len(c.NullReasons) > 0 || c.Scale != 0 || len(c.Levels) != 0 || c.Reference != "" || c.Format != "" {
					return nil, nil, at("EXACT_SCHEMA", "Review header, column ID, decimal type, unit and null token.", c.ID, i)
				}
				seen[v] = true
				continue
			}
			if len(v) > 4096 {
				return nil, nil, at("FIELD_SIZE", "Exact fields may contain at most 4096 bytes.", c.ID, i)
			}
			if v == "" || len(c.Nulls) == 1 && c.Nulls[0] == v {
				nums[j] = absent
				missing[j]++
				continue
			}
			n, ok := decimal(v)
			if !ok {
				return nil, nil, at("INVALID_DECIMAL", "Use up to 9 integral and 6 fractional digits, or review a general decimal schema.", c.ID, i)
			}
			nums[j] = n
			values[j] = strconv.FormatInt(n, 10)
		}
		if i > 0 {
			typed = append(typed, values)
			d.rows = append(d.rows, nums)
			if i <= 12 {
				sample := make([]any, len(fields))
				for k, v := range fields {
					sample[k] = v
				}
				t.Sample = append(t.Sample, sample)
			}
		}
	}
	if len(typed) == 0 {
		return nil, nil, Fail("EMPTY", "Include at least one observation.")
	}
	t.Quality["missing"] = missing
	t.Rows = len(typed)
	t.Typed = Digest(typed)
	d.typed = t.Typed
	return d, t, nil
}
func (d *data) index(id string) int {
	for i, c := range d.cols {
		if c.ID == id {
			return i
		}
	}
	return -1
}
