// SPDX-License-Identifier: Apache-2.0
package exact

import (
	"bytes"
	"encoding/csv"
	"io"
	"strconv"
	"strings"
	"unicode/utf8"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Inspect returns raw spellings and a proposal. It grants no validation
// ticket and cannot be used as an input to an analysis.
func Inspect(r io.Reader, l Limits) Output {
	b, e := io.ReadAll(io.LimitReader(r, 8*MiB+1))
	if e != nil || len(b) > 8*MiB {
		return Output{Error: Fail("SOURCE_SIZE", "Exact CSV is limited to 8 MiB.")}
	}
	if !utf8.Valid(b) || bytes.HasPrefix(b, []byte{0xef, 0xbb, 0xbf}) || bytes.Contains(b, []byte{0}) {
		return Output{Error: Fail("EXACT_SCHEMA", "Provide UTF-8 text without a BOM or NUL.")}
	}
	p := Inspection{Proposal: Schema{Format: "csv@1.0.0"}, Quality: Map{"emptyIsMissing": true}}
	for i := 0; len(b) > 0 && i <= 12; i++ {
		row, rest, newline := bytes.Cut(b, []byte{'\n'})
		b = rest
		if newline {
			row = bytes.TrimSuffix(row, []byte{'\r'})
		}
		if len(row) == 0 || len(row) > 65536 || bytes.Contains(row, []byte{'\r'}) {
			return Output{Error: at("RECORD", "Check exact record size and line endings.", "", i)}
		}
		reader := csv.NewReader(bytes.NewReader(row))
		reader.FieldsPerRecord = len(p.Proposal.Columns)
		fields, err := reader.Read()
		if err != nil || len(fields) == 0 || len(fields) > 16 {
			return Output{Error: at("CSV", "Review exact CSV quoting and width.", "", i)}
		}
		if len(fields) > l.Columns {
			return Output{Error: Fail("WIDTH", "Check the current column limit.")}
		}
		sample := []any{}
		seen := map[string]bool{}
		for j, v := range fields {
			id := "c" + strconv.Itoa(j+1)
			if i == 0 {
				if len(v) == 0 || len(v) > 64 || seen[v] {
					return Output{Error: at("EXACT_SCHEMA", "Check unique headers up to 64 bytes.", id, i)}
				}
				seen[v] = true
				p.Proposal.Columns = append(p.Proposal.Columns, Column{ID: id, Name: v, Type: "decimal"})
			} else {
				if len(v) > 4096 {
					return Output{Error: at("FIELD_SIZE", "Exact fields may contain at most 4096 bytes.", id, i)}
				}
				if len(v) > 256 {
					v = strings.ToValidUTF8(v[:256], "") + "…"
					p.Quality["clipped"] = true
				}
				sample = append(sample, v)
			}
		}
		if i != 0 {
			p.Sample = append(p.Sample, sample)
		}
	}
	if len(p.Sample) == 0 {
		return Output{Error: Fail("EMPTY", "Include at least one observation.")}
	}
	return Output{Inspection: &p}
}
