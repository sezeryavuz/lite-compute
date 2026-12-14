// SPDX-License-Identifier: Apache-2.0
package api

import (
	"net/url"
	"slices"
	"strings"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/provider"
)

type catalogueFilter struct {
	needle, creator, tag, right, format, record string
	from, until                                 int64
	method                                      *descriptor
}

func (s *Service) searchSpec(q url.Values) (catalogueFilter, bool) {
	record, ok := recordFilter(q)
	if !ok {
		return catalogueFilter{}, false
	}
	f := catalogueFilter{
		needle: strings.ToLower(q.Get("q")), creator: strings.ToLower(q.Get("creator")),
		tag: q.Get("tag"), right: q.Get("rights"), format: q.Get("format"), record: record,
	}
	for _, key := range []string{"q", "creator", "tag", "rights", "owner", "format", "method", "from", "to"} {
		if len(q[key]) > 1 || len(q.Get(key)) > 512 {
			return f, false
		}
	}
	if !slices.Contains([]string{"", "metadata", "rows", "results", "originals", "private", "fetch"}, f.right) ||
		!slices.Contains([]string{"", "csv@1.0.0", "csv", "tsv", "json", "jsonl", "parquet"}, f.format) ||
		!slices.Contains([]string{"", "owner"}, q.Get("owner")) {
		return f, false
	}
	if q.Get("method") != "" {
		for i, d := range catalogue {
			if q.Get("method") == implementation(d.key) {
				f.method = &catalogue[i]
				break
			}
		}
		if f.method == nil {
			return f, false
		}
	}
	for _, key := range []string{"from", "to"} {
		if q.Get(key) == "" {
			continue
		}
		instant, e := time.Parse(time.DateOnly, q.Get(key))
		if e != nil {
			return f, false
		}
		if key == "from" {
			f.from = instant.Unix()
		} else {
			f.until = instant.AddDate(0, 0, 1).Unix()
		}
	}
	return f, f.until == 0 || f.until > f.from
}
func recordFilter(q url.Values) (string, bool) {
	if !q.Has("recordId") {
		return "", true
	}
	id := q.Get("recordId")
	return id, len(q["recordId"]) == 1 && provider.ValidRecordID(id)
}

func (p Principal) acquiredFile(v Version) (string, string) {
	if !p.has("catalog:read") || len(v.Inputs) != 0 || v.Raw.ID == "" {
		return "", ""
	}
	record, _ := v.Origin["recordId"].(string)
	file, _ := v.Origin["fileKey"].(string)
	if file == "" || !provider.ValidRecordID(record) {
		return "", ""
	}
	return record, file
}

func (f catalogueFilter) permitted(d Dataset) bool {
	r := d.Rights
	return (f.tag == "" || slices.Contains(d.Tags, f.tag)) &&
		strings.Contains(strings.ToLower(r.Creator), f.creator) &&
		d.Created >= f.from && (f.until == 0 || d.Created < f.until) &&
		map[string]bool{"": true, "metadata": r.Metadata, "results": r.Results, "rows": r.Rows, "originals": r.Originals,
			"private": !r.Metadata && !r.Results && !r.Rows && !r.Originals, "fetch": r.Fetch}[f.right]
}
func (f catalogueFilter) text(fields ...string) bool {
	for _, s := range fields {
		if strings.Contains(strings.ToLower(s), f.needle) {
			return true
		}
	}
	return false
}

// Short unit names often occur by chance within random identifiers.
// Reserve free-text matching for human metadata and stable column names.
func (f catalogueFilter) matchesID(id string) bool {
	return id != "" && strings.EqualFold(f.needle, id)
}
func (f catalogueFilter) includes(d Dataset) bool {
	return f.text(d.Title, d.Description, d.Rights.Creator, d.Rights.Source, d.Rights.Citation, d.Rights.Version,
		d.Rights.License, d.Rights.PersistentID) || f.matchesID(d.ID) || f.text(d.Tags...)
}
func (s *Service) matches(c *call, d Dataset, f catalogueFilter) (bool, error) {
	general := f.includes(d)
	if general && f.format == "" && f.method == nil && f.record == "" {
		return true, nil
	}
	if !c.p.has("data:read") || f.method != nil && !c.p.has("methods:read") {
		return false, nil
	}
	match := false
	err := s.recent("version", d.ID, func(key string) bool {
		var v Version
		if !s.get(c, key, "version", &v) {
			return true
		}
		if f.format != "" && f.format != v.Table.Schema.Format {
			return true
		}
		if f.method != nil && (s.available(f.method.key) != "" || compatibility(*f.method, v.Table.Schema) != "") {
			return true
		}
		// Apply all version filters to the same authorized original. A
		// manually entered source name or DOI is not a transfer receipt.
		record, file := c.p.acquiredFile(v)
		if f.record != "" && f.record != record {
			return true
		}
		match = general || f.text(v.Note) || f.matchesID(v.ID) || f.matchesID(record) || f.matchesID(file)
		for _, col := range v.Table.Schema.Columns {
			if match || f.text(col.Name, col.ID, col.Unit) {
				match = true
				break
			}
		}
		return !match
	})
	return match, err
}

// Only rules that can be decided from a schema belong here. The full
// population, design, precision and rank checks are mandatory at preview.
func compatibility(d descriptor, schema Schema) string {
	if (d.section == "C0") != (schema.Format == "csv@1.0.0") {
		return "Use the matching table representation"
	}
	if d.key == "profile" || d.key == "frequency" {
		return ""
	}
	type role func(Column) bool
	usable := func(c Column) bool {
		if c.Unit == "mixed" {
			return false
		}
		for _, reason := range c.NullReasons {
			if reason == "left_censored" || reason == "right_censored" {
				return false
			}
		}
		return true
	}
	number := func(c Column) bool {
		return usable(c) && slices.Contains([]string{"int64", "decimal", "float64"}, c.Type)
	}
	ordinal := func(c Column) bool { return number(c) || usable(c) && c.Type == "ordered" }
	key := func(c Column) bool { return usable(c) && c.Type != "bool" }
	predictor := func(c Column) bool {
		return (number(c) && c.ID != "Intercept") || usable(c) && slices.Contains([]string{"ordered", "category"}, c.Type) && len(c.Levels) >= 2 && len(c.Levels) <= 32
	}
	multiplicative := func(c Column) bool { return number(c) && c.Unit != "K" && c.Unit != "°C" }
	probability := func(c Column) bool { return number(c) && c.Unit == "1" }
	roles := []role{number}
	reason := "Convert mixed units or choose an uncensored numeric column"
	switch d.key {
	case "summary":
		roles = []role{multiplicative}
		reason = "Choose an additive quantity. Use a general table for absolute temperatures."
	case "wilson":
		roles = []role{usable}
		reason = "Choose a binary outcome"
	case "chi_square", "fisher":
		roles = []role{usable, usable}
		reason = "Choose separate response and group columns after unit review"
	case "spearman":
		roles = []role{ordinal, ordinal}
		reason = "Choose two numeric or ordered measures"
	case "mann_whitney", "kruskal":
		roles = []role{ordinal, usable}
		reason = "Choose a numeric or ordered response and a separate group"
	case "ols1", "covariance", "pearson":
		roles = []role{number, number}
		reason = "Choose two numeric columns with reviewed units"
	case "linear", "hc3":
		roles = []role{number, predictor}
		reason = "Add a distinct numeric or categorical predictor to the numeric response"
	case "holm", "bh":
		roles = []role{probability}
		reason = "Choose a dimensionless column of unadjusted probabilities"
	case "dot", "norm":
		roles = []role{multiplicative}
		reason = "Choose a number in a multiplicative unit"
	default:
		if strings.Contains(d.parameters, "group") {
			roles = append(roles, usable)
			reason = "Choose a numeric measurement and a distinct group or visit label"
		}
	}

	// Assign up to three distinct columns to roles. If a column could be a
	// measurement or a unit key, try rematching it before rejecting the table.
	if d.design != "descriptive" {
		roles = append(roles, key)
	}
	matches := make([]int, len(schema.Columns))
	var assign func(int, []bool) bool
	assign = func(index int, seen []bool) bool {
		for i, c := range schema.Columns {
			if seen[i] || !roles[index](c) {
				continue
			}
			seen[i] = true
			if matches[i] == 0 || assign(matches[i]-1, seen) {
				matches[i] = index + 1
				return true
			}
		}
		return false
	}
	for i := range roles {
		if !assign(i, make([]bool, len(matches))) {
			if i == len(roles)-1 && d.design != "descriptive" {
				return "Identify a separate sampling key for independent units"
			}
			return reason
		}
	}
	return ""
}
