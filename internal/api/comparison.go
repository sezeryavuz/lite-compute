// SPDX-License-Identifier: Apache-2.0
package api

import (
	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Match only dimensions already declared in both saved designs. A paired
// analysis repeats unit IDs by construction. It cannot fall back to the
// unit alone when the two designs disagree about how to identify a visit.
func comparisonFields(a, b Run, study bool) (string, string) {
	left, _ := a.Recipe["design"].(Map)
	right, _ := b.Recipe["design"].(Map)
	key, _ := left["unitKey"].(string)
	if key == "" || key != right["unitKey"] {
		return "", ""
	}
	pairedA, pairedB := pairedOrder(a.Recipe["method"]), pairedOrder(b.Recipe["method"])
	if !study || !pairedA && !pairedB {
		return key, ""
	}
	visit, _ := left["visit"].(string)
	if !pairedA || !pairedB || left["kind"] != "paired" || right["kind"] != "paired" ||
		visit == "" || visit == key || visit != right["visit"] || visit != a.Recipe["group"] || visit != b.Recipe["group"] {
		return "", ""
	}
	return key, visit
}

// A read-time comparison verifies the material in addition to comparing
// saved digests. Verify each immutable object only once across both graphs.
func (s *Service) compareGraph(p Principal, r Run, visit string, checked map[string]Object) ([]Map, string, bool, error) {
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
	unsafeKey := review.fault() != nil || rounded[key] || visit != "" && (rounded[visit] || reviewSampling(r))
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

func comparisonBasis(alignment any, paired bool) string {
	const positions = " Compared positions only. A different row may occupy the same position."
	subject := "The sampling key"
	if paired {
		subject = "The unit and visit combination"
	}
	switch alignment {
	case "unit_visit":
		return "Matched each unit and visit across both complete files, including excluded rows. Each move, addition or removal counts once, plus changes to shared values."
	case "unique":
		return "Matched rows by the complete, unique sampling key. Each added, removed or moved row counts once, plus edits to shared values."
	case "non_unique":
		return subject + " was missing, blank or repeated." + positions
	case "unverified":
		return subject + " lacks a verified exact identity. Check for rounding, censoring or mixed units." + positions
	case "incompatible":
		return subject + " differs in definition across the files." + positions
	}
	if paired {
		return "The two designs do not share a unit and visit key." + positions
	}
	return "Compared source positions. Check row order before attributing an edit to an observation."
}
