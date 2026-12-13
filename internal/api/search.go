// SPDX-License-Identifier: Apache-2.0
package api

import (
	"net/url"
	"slices"
	"strings"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type catalogueFilter struct {
	needle, creator, tag, right, format string
	from, until                         int64
	method                              *descriptor
}

func (s *Service) searchSpec(q url.Values) (catalogueFilter, bool) {
	f := catalogueFilter{needle: strings.ToLower(q.Get("q")), creator: strings.ToLower(q.Get("creator")), tag: q.Get("tag"), right: q.Get("rights"), format: q.Get("format")}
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
	return strings.EqualFold(f.needle, id)
}
func (f catalogueFilter) includes(d Dataset) bool {
	return f.text(d.Title, d.Description, d.Rights.Creator, d.Rights.Source, d.Rights.Citation, d.Rights.Version,
		d.Rights.License, d.Rights.PersistentID) || f.matchesID(d.ID) || f.text(d.Tags...)
}
func (s *Service) matches(c *call, d Dataset, f catalogueFilter) (bool, error) {
	general := f.includes(d)
	if general && f.format == "" && f.method == nil {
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
		match = general || f.text(v.Note) || f.matchesID(v.ID)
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
	numbers, available, factors, ordered := 0, 0, 0, 0
	for _, c := range schema.Columns {
		if c.Unit == "mixed" {
			continue
		}
		available++
		if c.Type == "ordered" {
			ordered++
		}
		if slices.Contains([]string{"int64", "decimal", "float64"}, c.Type) {
			numbers++
		}
		if slices.Contains([]string{"category", "ordered"}, c.Type) {
			factors++
		}
	}
	switch d.key {
	case "profile", "frequency", "wilson":
		return ""
	case "chi_square", "fisher":
		if available < 2 {
			return "Choose two columns after unit review"
		}
		return ""
	case "spearman":
		if numbers+ordered < 2 {
			return "Choose two numeric or ordered measures"
		}
		return ""
	case "mann_whitney", "kruskal":
		if numbers+ordered == 0 || available < 2 {
			return "Choose a numeric or ordered response and a separate group"
		}
		return ""
	case "ols1", "covariance", "pearson":
		if numbers < 2 {
			return "Choose two numeric columns with reviewed units"
		}
	case "linear", "hc3":
		if numbers+factors < 2 {
			return "Add a distinct numeric or categorical predictor"
		}
	}
	if numbers == 0 {
		return "Convert mixed units or choose a numeric column"
	}
	if strings.Contains(d.parameters, "group") && available < 2 {
		return "Choose a separate group or visit column"
	}
	return ""
}
