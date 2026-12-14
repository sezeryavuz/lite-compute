// SPDX-License-Identifier: Apache-2.0
package api

import (
	"encoding/json/jsontext"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A version can include a substantial preview and column profiles. A
// selector only needs identifiers, labels and the available actions.
func versionSummary(v Version) Map {
	fields := []Map{}
	for _, col := range v.Table.Schema.Columns[:min(5, len(v.Table.Schema.Columns))] {
		fields = append(fields, Map{"name": col.Name, "unit": col.Unit})
	}
	return Map{"id": v.ID, "dataset": v.Dataset, "note": v.Note, "created": v.Created,
		"format": v.Table.Schema.Format, "rows": v.Table.Rows, "columns": len(v.Table.Schema.Columns),
		"fields": fields, "original": v.Raw.ID != "", "prepared": v.Material.ID != ""}
}

// Count the offset only after checking all sources. Keep the packed bytes
// instead of retaining the decoded samples and profiles for 200 versions.
func (s *Service) versionPage(c *call, dataset string) answer {
	offset, limit, valid := c.page()
	q := c.r.URL.Query()
	if !valid || len(q["view"]) > 1 || q.Has("view") && q.Get("view") != "summary" && q.Get("view") != "full" {
		return invalid()
	}
	summary := q.Get("view") == "summary"
	skip := offset
	available := 4 * MiB
	ids := []string{}
	items := []jsontext.Value{}
	more := false
	var reviewErr error
	e := s.recent("version", dataset, func(id string) bool {
		if c.r.Context().Err() != nil {
			return false
		}
		if !s.allowed(c.p, id) {
			return true
		}
		if skip > 0 {
			skip--
			return true
		}
		if len(items) == limit {
			more = true
			return false
		}
		var v Version
		if Get(s.store.DB, id, "version", &v) != nil {
			return true
		}
		v = c.p.visibleVersion(v)
		var payload any = v
		var hold preparationReview
		if len(v.Inputs) > 0 {
			hold, reviewErr = s.reviewPreparation(c.p, v.ID)
			if reviewErr != nil {
				return false
			}
		}
		if summary {
			item := versionSummary(v)
			hold.annotate(item)
			payload = item
		} else if hold.fault() != nil {
			payload = heldVersion{v, hold}
		}
		b := Canon(payload)
		if len(items) > 0 && len(b) > available {
			more = true
			return false
		}
		ids = append(ids, id)
		items = append(items, jsontext.Value(b))
		available -= len(b)
		return true
	})
	if e != nil {
		return storage()
	}
	if reviewErr != nil {
		return problem(reviewErr)
	}
	if !s.auth.valid(c.p) || c.r.Context().Err() != nil {
		return hidden()
	}
	for _, id := range ids {
		if !s.allowed(c.p, id) {
			return hidden()
		}
	}
	body := Map{"items": items}
	if more {
		body["nextOffset"] = offset + len(items)
	}
	return ok(body)
}
