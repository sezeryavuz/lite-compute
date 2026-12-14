// SPDX-License-Identifier: Apache-2.0
package api

import (
	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A read-time comparison verifies the material in addition to comparing
// saved digests. Verify each immutable object only once across both graphs.
func (s *Service) compareGraph(p Principal, r Run, checked map[string]Object) ([]Map, string, bool, error) {
	g, e := s.lineage(p, r.Version)
	if e != nil {
		return nil, "", false, e
	}
	valid := func(obj Object) bool {
		if obj.ID == "" {
			return obj == (Object{})
		}
		if seen, ok := checked[obj.ID]; ok {
			return seen == obj
		}
		if !s.store.Valid(obj) {
			return false
		}
		checked[obj.ID] = obj
		return true
	}
	if !valid(r.Detail) || !valid(r.Membership) {
		return nil, "", false, ErrStorage
	}
	var ancestry []Map
	var identities []string
	for _, v := range g {
		if !valid(v.Raw) || !valid(v.Material) || !valid(v.Membership) {
			return nil, "", false, ErrStorage
		}
		n := Map{"inputs": v.parents, "raw": v.Raw.SHA, "schema": Digest(v.Table.Schema), "typed": v.Table.Typed, "rows": v.Table.Rows}
		if v.pinned() != "" {
			n["implementation"] = v.pinned()
		}
		if v.Raw.ID != "" {
			d, err := Data(s.store.DB, v.Dataset)
			if err != nil {
				return nil, "", false, err
			}
			identity := Digest([]any{d.Rights.Source, d.Rights.PersistentID, d.Rights.Version, v.Origin})
			if p.Owner || p.has("catalog:read") && d.Rights.Metadata {
				identities = append(identities, identity)
				n["sourceIdentity"] = identity
			}
		} else {
			n["transform"] = v.Transform
		}
		ancestry = append(ancestry, n)
	}
	if !g.validRun(r) {
		return nil, "", false, Fail("CORRUPT", "Stored comparison evidence differs. Inspect a trusted copy.")
	}
	review, rounded := g.matchingHistory()
	review.annotate(ancestry[len(ancestry)-1])
	// A key that came through a floating-point representation can be
	// unique on both sides and still refer to two different original IDs.
	design, _ := r.Recipe["design"].(Map)
	key, _ := design["unitKey"].(string)
	unsafeKey := review.ReviewUnits || review.ReviewKeys || rounded[key]
	return ancestry, Digest(identities), unsafeKey, nil
}
func (g graph) validRun(r Run) bool {
	if len(g) == 0 || g[len(g)-1].ID != r.Version || r.Dataset != g[len(g)-1].Dataset || len(r.Result.Hashes) != len(layers)-1 {
		return false
	}
	for _, key := range layers {
		if key != "environment" && !isDigest(r.Result.Hashes[key]) {
			return false
		}
	}
	if !validTargets(r.Environment, g[len(g)-1].Table.Schema.Format) {
		return false
	}
	expected := map[string]string{
		"counts": Digest(r.Result.Counts), "diagnostics": r.Detail.SHA, "estimates": Digest(r.Result.Estimates),
		"exclusions": Digest(r.Result.Exclusions), "warnings": Digest(r.Result.Warnings), "summary": Digest(summaryEstimates(r)),
	}
	g.fingerprint(expected, r.Recipe, r.Environment)
	for k, v := range expected {
		if r.Result.Hashes[k] != v {
			return false
		}
	}
	return true
}
