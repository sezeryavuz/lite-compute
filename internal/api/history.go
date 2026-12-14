// SPDX-License-Identifier: Apache-2.0
package api

import (
	"github.com/sezeryavuz/lite-compute/internal/verification"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Fetch bounded pages of candidate IDs, closing the single connection before
// checking access to every input. Apply pagination after permission checks.
func (s *Service) recent(kind, dataset string, visit func(string) bool) error {
	var before int64 = 1 << 62
	for {
		stmt := "SELECT rowid,id FROM datasets WHERE rowid<?"
		args := []any{before}
		if kind != "" {
			stmt = "SELECT rowid,id FROM records WHERE rowid<? AND kind=?"
			args = append(args, kind)
			if dataset != "" {
				stmt += " AND dataset=?"
				args = append(args, dataset)
			}
		}
		rows, e := s.store.DB.Query(stmt+" ORDER BY rowid DESC LIMIT 100", args...)
		if e != nil {
			return e
		}
		var ids []string
		for rows.Next() {
			var id string
			if rows.Scan(&before, &id) != nil {
				rows.Close()
				return ErrStorage
			}
			ids = append(ids, id)
		}
		if rows.Err() != nil || rows.Close() != nil {
			return ErrStorage
		}
		for _, id := range ids {
			if !visit(id) {
				return nil
			}
		}
		if len(ids) < 100 {
			return nil
		}
	}
}
func (s *Service) history(c *call) answer {
	off, n, yes := c.page()
	if !yes {
		return invalid()
	}
	kind := "run"
	if strings.HasSuffix(c.r.URL.Path, "/jobs") {
		kind = "job"
	}
	q := c.r.URL.Query()
	items := []Map{}
	type sourceReview struct {
		preparationReview
		schema Schema
	}
	reviews := map[string]sourceReview{}
	var reviewErr error
	e := s.recent(kind, q.Get("dataset"), func(id string) bool {
		var item, recipe, env Map
		if kind == "run" {
			var r Run
			if !s.get(c, id, kind, &r) {
				return true
			}
			item = Map{"id": id, "method": r.Recipe["method"], "created": r.Created, "counts": r.Result.Counts, "dataset": r.Dataset, "version": r.Version}
			recipe, env = r.Recipe, r.Environment
			if reviewSampling(r) {
				item["reviewSampling"] = true
			}
			if state := r.Verification["state"]; state != nil {
				item["verification"] = state
				if verification.ReviewTransfer(r.Recipe, r.Environment, state) {
					item["reviewTransfer"] = true
				}
			}
		} else {
			var j Job
			if !s.get(c, id, kind, &j) {
				return true
			}
			item = Map{"id": id, "method": j.Recipe["method"], "created": j.Created, "state": j.State, "dataset": j.Dataset, "version": j.Version, "run": j.Run}
			if j.Error != nil {
				item["error"] = j.Error.Code
			}
		}
		if v := q.Get("version"); v != "" && item["version"] != v {
			return true
		}
		if off > 0 {
			off--
			return true
		}
		if kind == "run" {
			id := item["version"].(string)
			hold, known := reviews[id]
			if !known {
				var g graph
				g, reviewErr = s.lineage(c.p, id)
				if reviewErr != nil {
					return false
				}
				hold = sourceReview{g.review(), g[len(g)-1].Table.Schema}
				reviews[id] = hold
			}
			hold.annotate(item)
			if savedLevels(hold.schema, recipe, env["numericLevels"]) != nil {
				item["reviewLevels"] = true
			}
			if CheckThresholds(hold.schema, recipe) != nil {
				item["reviewFilter"] = true
			}
		}
		items = append(items, item)
		return len(items) < n
	})
	if e != nil {
		return storage()
	}
	if reviewErr != nil {
		return problem(reviewErr)
	}
	return ok(Map{"items": items})
}
