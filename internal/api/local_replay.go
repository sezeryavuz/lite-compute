// SPDX-License-Identifier: Apache-2.0
package api

import (
	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"strings"
)

// Replay against a stored reference is local processing. No permission to
// create a distributable artifact is implied and no export is created.
func (s *Service) localReplay(c *call) answer {
	if !c.p.has("run:read") || !c.p.has("data:read") || !c.p.has("methods:read") {
		return denied()
	}
	if len(c.body) > 0 && !c.decode(&struct{}{}) {
		return invalid()
	}
	var r Run
	if !s.get(c, c.id(), "run", &r) {
		return hidden()
	}
	g, e := s.lineage(c.p, r.Version)
	if e != nil {
		return problem(e)
	}
	if f := g.checkLimits(s.store.Limits); f != nil {
		return problem(f)
	}
	v := g[len(g)-1].Version
	if f := savedSelection(v.Table.Schema, r.Recipe); f != nil {
		return problem(f)
	}
	if f := savedLevels(v.Table.Schema, r.Recipe, r.Environment["numericLevels"]); f != nil {
		return problem(f)
	}
	if !s.installed(r.Recipe, v.Table.Schema.Format) {
		return fail(422, "BLOCKED", "The original method is unavailable.")
	}
	if !g.validRun(r) || !s.store.Valid(r.Detail) || r.Membership.ID != "" && !s.store.Valid(r.Membership) {
		return fail(422, "CORRUPT", "Stored verification evidence differs.")
	}
	bytes := int64(0)
	for _, source := range g {
		if source.Raw.ID == "" {
			continue
		}
		if !s.store.Valid(source.Raw) {
			return fail(422, "CORRUPT", "One or more original inputs have changed.")
		}
		bytes += source.Raw.Bytes
	}
	if !s.auth.valid(c.p) || !s.allowed(c.p, r.ID) {
		return hidden()
	}
	ref := Reference{Counts: r.Result.Counts, Hashes: r.Result.Hashes, Warnings: r.Result.Warnings, Estimates: r.Result.Estimates, Environment: Digest(r.Environment)}
	tag := s.ticket(c, []any{"local", r.ID, v.ID, ref, s.env})
	if strings.HasSuffix(c.r.URL.Path, "/preview") {
		c.tag(tag)
		return ok(reviewEnvironment(g.environment(s.env, true), r.Environment, v.Table.Schema.Format, Map{"referenceRun": r.ID, "version": v.ID, "recipe": r.Recipe, "cache": false, "originalBytes": bytes}))
	}
	if !c.match(tag) {
		return stale()
	}
	return s.submit(c, v, r.Recipe, &ref, "", r.ID)
}
