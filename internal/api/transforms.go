// SPDX-License-Identifier: Apache-2.0
package api

import (
	"database/sql"
	"os"
	"path/filepath"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func (s *Service) transform(c *call) answer {
	var v, r Version
	if !s.get(c, c.id(), "version", &v) {
		return hidden()
	}
	var x struct {
		Right string `json:"right"`
		Steps []Map  `json:"steps"`
		Note  string `json:"note"`
	}
	if !c.decode(&x) || len(x.Steps) < 1 || len(x.Steps) > 32 {
		return invalid()
	}
	if v.Material.ID == "" {
		return fail(422, "EXACT_MODE", "Review the original as general CSV before transforming.")
	}
	inputs := []string{v.ID}
	q := Request{Action: "transform", Schema: v.Table.Schema, Recipe: Map{"steps": x.Steps}}
	size := v.Input().Bytes
	right := ""
	if x.Right != "" {
		if !s.get(c, x.Right, "version", &r) {
			return hidden()
		}
		if v.ID == r.ID || r.Material.ID == "" {
			return invalid()
		}
		if !s.store.Valid(r.Input()) {
			return storage()
		}
		inputs = append(inputs, r.ID)
		q.Right = &r.Table.Schema
		size += r.Input().Bytes
		right = s.store.Path(r.Input())
	}
	for _, step := range x.Steps {
		if step["op"] == "derive" || step["op"] == "filter" {
			if _, f := packExpression(step); f != nil {
				return problem(f)
			}
		}
	}
	// Count the whole computation graph, including transformations on both arms.
	total, joins, derived := len(x.Steps), 0, 0
	for _, step := range x.Steps {
		if step["op"] == "join" {
			joins++
		}
		if step["op"] == "derive" {
			derived++
		}
	}
	seen := map[string]bool{}
	var visit func(Version) bool
	visit = func(w Version) bool {
		if seen[w.ID] {
			return true
		}
		seen[w.ID] = true
		if steps, ok := w.Transform["steps"].([]any); ok {
			total += len(steps)
			for _, v := range steps {
				step, ok := v.(Map)
				if !ok {
					return false
				}
				if step["op"] == "join" {
					joins++
				}
				if step["op"] == "derive" {
					derived++
				}
			}
		}
		for _, id := range w.Inputs {
			var parent Version
			if !s.get(c, id, "version", &parent) || !visit(parent) {
				return false
			}
		}
		return true
	}
	if !visit(v) || x.Right != "" && !visit(r) || total > 32 || joins > 2 || derived > 16 {
		return fail(422, "STEP_LIMIT", "Review all upstream steps, joins and derived columns.")
	}
	if !s.queue.acquire("parquet") {
		return busy()
	}
	defer s.queue.release("parquet")
	if !s.store.Valid(v.Input()) {
		return storage()
	}
	projected := min(s.store.Limits.Expanded, 8*size+4*MiB)
	release, e := s.store.Reserve(projected, min(s.store.Limits.Scratch, projected*2))
	if e != nil {
		return problem(e)
	}
	defer release()
	return s.work(c.r.Context(), q, s.store.Path(v.Input()), right, func(o Output, dir string) answer {
		for _, id := range inputs {
			if !s.allowed(c.p, id) {
				return hidden()
			}
		}
		if !s.auth.valid(c.p) || c.r.Context().Err() != nil {
			return hidden()
		}
		// The worker has no access to identities. Attribute the reviewed step
		// here without passing a token or a session to the execution process.
		audit, found := o.Table.Quality["history"].([]any)
		if !found || len(audit) != len(x.Steps) {
			return storage()
		}
		author := "owner"
		if !c.p.Owner {
			author = "client:" + c.p.ID
		}
		before := float64(v.Table.Rows)
		for i, entry := range audit {
			item, ok := entry.(Map)
			if !ok || item["op"] != x.Steps[i]["op"] || item["before"] != before || item["step"] != float64(i+1) {
				return storage()
			}
			n, ok := item["after"].(float64)
			digest, has := item["typed"].(string)
			if !ok || !has || !isDigest(digest) || n < 1 || n != float64(int(n)) || n > float64(s.store.Limits.Rows) {
				return storage()
			}
			if i == len(audit)-1 && (digest != o.Table.Typed || n != float64(o.Table.Rows)) {
				return storage()
			}
			before = n
			item["author"] = author
			item["inputs"] = inputs
		}
		preview := Map{"inputs": inputs, "recipe": q.Recipe, "before": v.Table.Rows, "table": o.Table, "note": x.Note}
		tag := s.ticket(c, preview)
		if strings.HasSuffix(c.r.URL.Path, "/preview") {
			c.tag(tag)
			return ok(preview)
		}
		if !c.match(tag) {
			return stale()
		}
		path := filepath.Join(dir, "table.parquet")
		info, e := os.Lstat(path)
		if e != nil || info.Size() > projected {
			return fail(429, "OUTPUT_LIMIT", "Reduce transformation output.")
		}
		obj, e := s.store.SaveFile(path, projected)
		if e != nil {
			return problem(e)
		}
		w := Version{ID: ID(), Dataset: v.Dataset, Inputs: inputs, Transform: q.Recipe, Table: *o.Table, Material: obj, Note: x.Note, Created: Now()}
		if e = s.store.Tx(func(tx *sql.Tx) error {
			if !s.auth.valid(c.p) || c.r.Context().Err() != nil {
				return ErrInvisible
			}
			if err := s.freeze(tx, w); err != nil {
				return err
			}
			return finishOperation(tx, c.operation, 201, "version:"+w.ID)
		}); e != nil {
			return problem(e)
		}
		return created(w)
	})
}
