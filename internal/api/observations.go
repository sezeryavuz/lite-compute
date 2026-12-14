// SPDX-License-Identifier: Apache-2.0
package api

import (
	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Only a data reader of every input can follow record links. Never accept
// SQL selectors, storage paths, column expressions or upstream IDs here.
func (s *Service) records(c *call) answer {
	off, n, yes := c.page()
	if !yes {
		return invalid()
	}
	var v Version
	if !s.get(c, c.id(), "version", &v) {
		return hidden()
	}
	if f := s.engine.CheckReader(v.Table.Schema.Format); f != nil {
		return problem(f)
	}
	w := Window{Offset: off, Limit: n, Total: v.Table.Rows}
	lineage := "source"
	if len(v.Inputs) > 0 {
		lineage = "unavailable"
		if v.Table.Quality["lineage"] == "version-ordinals@1" {
			w.Linked = true
			lineage = "version-ordinals@1"
		}
		for _, id := range v.Inputs {
			var p Version
			if !s.get(c, id, "version", &p) {
				return hidden()
			}
			w.Inputs = append(w.Inputs, p.Table.Rows)
		}
	}
	page := func(items []Observation) answer {
		if !s.auth.valid(c.p) || !s.allowed(c.p, v.ID) {
			return hidden()
		}
		reply := Map{"version": v.ID, "inputs": v.Inputs, "lineage": lineage, "total": w.Total, "offset": off, "items": items}
		if len(items) > 0 && off+len(items) < w.Total {
			reply["nextOffset"] = off + len(items)
		}
		return ok(reply)
	}
	if off >= w.Total {
		return page([]Observation{})
	}
	if !s.queue.acquire(v.Table.Schema.Format, "") {
		return busy()
	}
	defer s.queue.release(v.Table.Schema.Format, "")
	if !s.store.Valid(v.Input()) {
		return storage()
	}
	return s.requestWork(c, []string{v.ID}, Request{Action: "records", Schema: v.Table.Schema, Window: &w}, s.store.Path(v.Input()), "", func(out Output, _ string) answer {
		return page(out.Records.Items)
	})
}
