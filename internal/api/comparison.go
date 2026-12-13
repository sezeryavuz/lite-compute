// SPDX-License-Identifier: Apache-2.0
package api

import (
	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// A read-time comparison verifies the material in addition to comparing
// saved digests. Verify each immutable object only once across both graphs.
func (s *Service) compareGraph(p Principal, r Run, checked map[string]Object) ([]Map, string, error) {
	g, e := s.lineage(p, r.Version)
	if e != nil {
		return nil, "", e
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
	if !valid(r.Detail) {
		return nil, "", ErrStorage
	}
	var ancestry []Map
	var identities []string
	for _, v := range g {
		if !valid(v.Raw) || !valid(v.Material) {
			return nil, "", ErrStorage
		}
		n := Map{"inputs": v.parents, "raw": v.Raw.SHA, "schema": Digest(v.Table.Schema), "typed": v.Table.Typed, "rows": v.Table.Rows}
		if v.Raw.ID != "" {
			d, err := Data(s.store.DB, v.Dataset)
			if err != nil {
				return nil, "", err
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
	expected := map[string]string{
		"counts": Digest(r.Result.Counts), "diagnostics": r.Detail.SHA, "estimates": Digest(r.Result.Estimates),
		"exclusions": Digest(r.Result.Exclusions), "warnings": Digest(r.Result.Warnings), "summary": Digest(summaryEstimates(r)),
	}
	g.fingerprint(expected, r.Recipe)
	for k, v := range expected {
		if r.Result.Hashes[k] != v {
			return nil, "", Fail("CORRUPT", "Stored comparison evidence differs. Inspect a trusted copy.")
		}
	}
	return ancestry, Digest(identities), nil
}
