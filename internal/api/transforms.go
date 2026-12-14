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
	if f := s.engine.CheckReader(v.Table.Schema.Format); f != nil {
		return problem(f)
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
	if f := v.CheckLimits(s.store.Limits); f != nil {
		return problem(f)
	}
	if f := r.CheckLimits(s.store.Limits); f != nil {
		return problem(f)
	}
	var estimate prepareCost
	var branches []graph
	for _, id := range inputs {
		g, err := s.lineage(c.p, id)
		if err != nil {
			return problem(err)
		}
		branches = append(branches, g)
	}
	if f := estimate.inherit(branches...); f != nil {
		return problem(f)
	}
	if f := estimate.propose(s.store.Limits, v.Table, r.Table, x.Steps, size); f != nil {
		return problem(f)
	}
	var labels [2]labelState
	var rounded [2]roundedFields
	for i, g := range branches {
		state, safe := g.labelState()
		if !safe {
			return problem(unitReview())
		}
		if g.reviewSpread() {
			return problem(spreadReview())
		}
		if g.reviewAnnotations() {
			return problem(annotationReview())
		}
		labels[i] = state
		if rounded[i], safe = g.keyState(); !safe {
			return problem(keyReview())
		}
	}
	for _, step := range x.Steps {
		if f := pinAnnotations(step); f != nil {
			return problem(f)
		}
		if hasOrderStatistics(step) {
			if rule, present := step["orderRule"]; present && rule != orderRule {
				return problem(spreadReview())
			}
			step["orderRule"] = orderRule
		}
		if step["op"] == "wide" {
			if rule, present := step["keyRule"]; present && rule != pivotRule {
				return fail(422, "PIVOT_KEY", "A pivot requires complete, exact keys.")
			}
			step["keyRule"] = pivotRule
		} else if step["op"] == "join" {
			if rule, present := step["keyRule"]; present && rule != joinRule {
				return fail(422, "JOIN_KEY", "A match requires a nonblank, exact key.")
			}
			step["keyRule"] = joinRule
		}
		if !rounded[0].apply(step, rounded[1]) {
			return fail(422, "MATCH_PRECISION", "Use an exact matching field from the original data. Casting a binary64 field cannot recover lost digits.")
		}
	}
	if !s.queue.acquire("parquet", v.Dataset) {
		return busy()
	}
	defer s.queue.release("parquet", v.Dataset)
	if !s.store.Valid(v.Input()) {
		return storage()
	}
	projected := estimate.SavedBytes
	hold, e := s.store.ReserveWorker(projected+estimate.MembershipBytes+reviewMetadata, "parquet")
	if e != nil {
		return problem(e)
	}
	defer hold.Release()
	return s.watchWork(c, inputs, hold, q, s.store.Path(v.Input()), right, func(o Output, dir string) answer {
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
		work := reportedCost(*o.Table)
		if work == 0 || work > estimate.Evaluations-estimate.Upstream || len(o.Table.Schema.Columns) > estimate.PeakColumns || o.Table.Rows > estimate.PeakRows {
			return storage()
		}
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
		mapSize, err := verifyChanges(dir, audit, x.Steps, r.Table.Rows, s.store.Limits.Rows, estimate.MembershipBytes)
		if err != nil {
			return storage()
		}
		// Validate the complete recipe, including label use across versions,
		// before issuing a preview ticket or publishing any worker output.
		for _, step := range x.Steps {
			if !labels[0].apply(step, labels[1]) {
				return problem(unitReview())
			}
		}
		preview := Map{"inputs": inputs, "recipe": q.Recipe, "before": v.Table.Rows, "table": o.Table, "note": x.Note, "estimate": estimate}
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
		obj, e := hold.SaveFile(path, projected)
		if e != nil {
			return problem(e)
		}
		var membership Object
		if mapSize != 0 {
			membership, e = hold.SaveFile(filepath.Join(dir, "membership"), mapSize)
			if e != nil {
				return problem(e)
			}
		}
		w := Version{Membership: membership, ID: ID(), Dataset: v.Dataset, Inputs: inputs, Transform: q.Recipe, Table: *o.Table, Material: obj, Note: x.Note, Created: Now()}
		if e = hold.Publish(func(tx *sql.Tx) error {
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
