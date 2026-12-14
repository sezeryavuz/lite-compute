// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bytes"
	"database/sql"
	"fmt"
	"os"
	"slices"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type source struct {
	Implementation string `json:"implementation,omitempty"`
	Schema         Schema `json:"schema"`
	Raw            string `json:"sha256"`
	Typed          string `json:"typed"`
	Citation       Rights `json:"rights"`
	Transform      Map    `json:"transform,omitempty"`
	Inputs         []int  `json:"inputs,omitempty"`
}
type plan struct {
	Recipe  Map      `json:"recipe"`
	Sources []source `json:"sources"`
}

func (s *Service) packageRun(c *call, r Run, mode, audience string, includeReceipts bool) (manifest, map[string]payload, error) {
	m := manifest{Format: "litecompute@1", Mode: mode, Audience: audience}
	parts := map[string]payload{}
	denied := fmt.Errorf("rights")
	if includeReceipts && (mode == "receipt" || !c.p.has("catalog:read")) {
		return m, nil, denied
	}
	if !slices.Contains([]string{"receipt", "recipe", "full"}, mode) || !c.p.has("run:read") || !s.allowed(c.p, r.ID) || audience == "" {
		return m, nil, denied
	}
	all, e := All(s.store.DB, r.ID)
	if e != nil {
		return m, nil, e
	}
	for _, d := range all {
		rights := d.Rights
		if !rights.Results || rights.Audience != audience || mode != "receipt" && (!rights.Metadata || !c.p.has("data:read")) ||
			mode == "full" && (!rights.Originals || !rights.Rows || !c.p.has("export:data")) {
			return m, nil, denied
		}
	}
	add := func(name string, v any) {
		data := Canon(v)
		m.Parts = append(m.Parts, part{name, Sum(data), int64(len(data))})
		parts[name] = payload{data: data}
	}
	g, e := s.lineage(c.p, r.Version)
	if e != nil {
		return m, nil, e
	}
	if fault := g.review().fault(); fault != nil {
		return m, nil, fault
	}
	if f := savedSelection(g[len(g)-1].Table.Schema, r.Recipe); f != nil {
		return m, nil, f
	}
	if f := savedLevels(g[len(g)-1].Table.Schema, r.Recipe, r.Environment["numericLevels"]); f != nil {
		return m, nil, f
	}
	if !validTargets(r.Environment, g[len(g)-1].Table.Schema.Format) {
		return m, nil, Fail("CORRUPT", "Stored numerical environment differs.")
	}
	if mode == "receipt" {
		add("result.json", receipt(r))
		return m, parts, nil
	}
	p := plan{Recipe: r.Recipe}
	for i, n := range g {
		d, e := Data(s.store.DB, n.Dataset)
		if e != nil {
			return m, nil, e
		}
		if includeReceipts && !m.addReceipt(i, n, d.Rights) {
			return m, nil, denied
		}
		p.Sources = append(p.Sources, source{Implementation: n.pinned(), Schema: n.Table.Schema, Raw: n.Raw.SHA, Typed: n.Table.Typed, Citation: d.Rights, Transform: n.Transform, Inputs: n.parents})
		if mode == "full" && n.Raw.ID != "" {
			name := sourceLabel(i, n.Table.Schema)
			if name == "" {
				return m, nil, denied
			}
			m.Parts = append(m.Parts, part{name, n.Raw.SHA, n.Raw.Bytes})
			parts[name] = payload{obj: n.Raw}
		}
	}
	if mode == "full" && r.Detail.Bytes > 0 && g[len(g)-1].Table.Schema.Format != "csv@1.0.0" {
		m.Parts = append(m.Parts, part{"diagnostics.jsonl", r.Detail.SHA, r.Detail.Bytes})
		parts["diagnostics.jsonl"] = payload{obj: r.Detail}
	}
	add("recipe.json", p)
	estimates := r.Result.Estimates
	if mode == "recipe" {
		estimates = summaryEstimates(r)
	}
	add("result.json", Reference{Hashes: r.Result.Hashes, Environment: Digest(r.Environment), Estimates: estimates, Summary: mode == "recipe", Counts: r.Result.Counts, Warnings: r.Result.Warnings})
	add("environment.json", r.Environment)
	return m, parts, nil
}
func (s *Service) export(c *call) answer {
	var r Run
	if !s.get(c, c.id(), "run", &r) {
		return hidden()
	}
	var x struct {
		Mode         string `json:"mode"`
		Audience     string `json:"audience"`
		FileReceipts bool   `json:"fileReceipts"`
	}
	if !c.decode(&x) || x.Mode == "receipt" && x.FileReceipts || x.Mode != "receipt" && x.Mode != "recipe" && x.Mode != "full" {
		return invalid()
	}
	m, _, e := s.packageRun(c, r, x.Mode, x.Audience, x.FileReceipts)
	if f, ok := e.(*Fault); ok && (f.Code == "UNIT_REVIEW" || f.Code == "KEY_REVIEW" || f.Code == "SPREAD_REVIEW" || f.Code == "FILTER_REVIEW" || f.Code == "LEVEL_REVIEW") {
		return problem(f)
	}
	if e != nil {
		return denied()
	}
	// A cross-library verification request must fit the metadata limit.
	// Keep earlier named parts readable under their original contracts.
	var metadata int64
	for _, part := range m.Parts {
		switch part.Label {
		case "result.json", "recipe.json", "environment.json":
			metadata += part.Bytes
		}
	}
	if metadata+int64(len(Canon(m))+len(checks(m))+len(m.Parts)+512) > MiB {
		return fail(422, "METADATA_LIMIT", "This export exceeds the replay metadata limit. Review the approved summaries or split the study.")
	}
	tag := s.ticket(c, m)
	if strings.HasSuffix(c.r.URL.Path, "/preview") {
		c.tag(tag)
		return ok(m)
	}
	if !c.match(tag) {
		return stale()
	}
	ex := export{ID: ID(), Run: r.ID, Manifest: m}
	e = s.store.Control(false, func(tx *sql.Tx) error {
		if !s.auth.valid(c.p) || c.r.Context().Err() != nil {
			return ErrInvisible
		}
		if _, e := All(tx, r.ID); e != nil {
			return e
		}
		if e := Put(tx, ex.ID, "export", r.Dataset, ex, Now()+int64(s.store.Limits.DraftHours)*3600, r.ID); e != nil {
			return e
		}
		return finishOperation(tx, c.operation, 201, "export:"+ex.ID)
	})
	if e != nil {
		return problem(e)
	}
	return created(ex)
}
func checks(m manifest) []byte {
	var b bytes.Buffer
	fmt.Fprintf(&b, "%s  manifest.json\n", Digest(m))
	for _, p := range m.Parts {
		fmt.Fprintf(&b, "%s  %s\n", p.SHA, p.Label)
	}
	return b.Bytes()
}
func (s *Service) download(c *call) answer {
	var ex export
	var r Run
	if !s.get(c, c.id(), "export", &ex) || !s.get(c, ex.Run, "run", &r) {
		return hidden()
	}
	ctx, done := s.watch(c, ex.ID, r.ID)
	defer done()
	if ctx.Err() != nil {
		return hidden()
	}
	m, parts, e := s.packageRun(c, r, ex.Manifest.Mode, ex.Manifest.Audience, len(ex.Manifest.FileReceipts) > 0)
	if ctx.Err() != nil {
		return hidden()
	}
	if e != nil || Digest(m) != Digest(ex.Manifest) {
		return denied()
	}
	label := c.r.PathValue("label")
	if label == "" {
		if strings.HasSuffix(c.r.URL.Path, "/bundle") {
			return s.bundle(ctx, c, m, parts)
		}
		return ok(m)
	}
	parts["checksums.sha256"] = payload{data: checks(m)}
	item, yes := parts[label]
	if !yes {
		return hidden()
	}
	if item.obj.ID != "" {
		if !s.store.Valid(item.obj) {
			return storage()
		}
		f, e := os.Open(s.store.Path(item.obj))
		if e != nil {
			return storage()
		}
		defer f.Close()
		return stream(ctx, c, label, item.obj.Bytes, f)
	}
	return stream(ctx, c, label, int64(len(item.data)), bytes.NewReader(item.data))
}

type Replay struct {
	DiagnosticDraft string    `json:"diagnosticDraft,omitempty"`
	Manifest        manifest  `json:"manifest"`
	Checksums       string    `json:"checksums"`
	Version         string    `json:"version"`
	Plan            plan      `json:"plan"`
	Reference       Reference `json:"reference"`
	Environment     Map       `json:"environment"`
}

func sourceLabel(i int, s Schema) string {
	if !KnownReader(s.Format) {
		return ""
	}
	return fmt.Sprintf("source-%02d.%s", i+1, strings.TrimSuffix(s.Format, "@1.0.0"))
}

func isDigest(s string) bool { return len(s) == 64 && strings.Trim(s, "0123456789abcdef") == "" }

// Inspect every part and the entire graph before the browser offers any data
// for storage. An independently delivered checksum is still needed for trust.
func (s *Service) inspect(x Replay) answer {
	m := x.Manifest
	if m.Mode == "receipt" || len(x.Plan.Sources) == 0 {
		return fail(422, "INCOMPLETE", "A receipt has no reproducible inputs.")
	}
	if m.Format != "litecompute@1" || m.Mode != "full" && m.Mode != "recipe" {
		return fail(422, "BLOCKED", "Use a compatible reader.")
	}
	corrupt := fail(422, "CORRUPT", "Verify all checksums against a trusted copy.")
	ref := x.Reference
	if len(x.Plan.Sources) > 64 || len(m.Parts) > 68 || !m.validReceipts(x.Plan.Sources) || x.Checksums != string(checks(m)) || Digest(x.Environment) != ref.Environment || m.Audience == "" || ref.Summary != (m.Mode == "recipe") {
		return corrupt
	}
	if len(ref.Hashes) != len(layers)-1 {
		return corrupt
	}
	for _, k := range layers {
		if k != "environment" && !isDigest(ref.Hashes[k]) {
			return corrupt
		}
	}
	field := "estimates"
	if ref.Summary {
		field = "summary"
	}
	if ref.Hashes[field] != Digest(ref.Estimates) || ref.Hashes["warnings"] != Digest(ref.Warnings) || ref.Hashes["counts"] != Digest(ref.Counts) || ref.Hashes["recipe"] != Digest(x.Plan.Recipe) {
		return corrupt
	}
	if !ref.Summary && Digest(summaryEstimates(Run{Result: Result{Estimates: ref.Estimates, Hashes: ref.Hashes}})) != ref.Hashes["summary"] {
		return corrupt
	}
	expected := map[string][]byte{"recipe.json": Canon(x.Plan), "result.json": Canon(ref), "environment.json": Canon(x.Environment)}
	originals := map[string]string{}
	var order []string
	referenced := make([]bool, len(x.Plan.Sources))
	g := make(graph, len(x.Plan.Sources))
	versions, present := x.Environment["implementations"]
	if present {
		m, ok := versions.(Map)
		if !ok || len(m) != 3 {
			return corrupt
		}
		for _, key := range []string{"parser", "transform", "analysis"} {
			pin, _ := m[key].(string)
			if !isDigest(pin) {
				return corrupt
			}
		}
	}
	if value, found := x.Environment["recomputedInputs"]; found && (value != true || !present) {
		return corrupt
	}
	for i, z := range x.Plan.Sources {
		if z.Implementation != "" && (!isDigest(z.Implementation) || z.Schema.Format == "csv@1.0.0" || !present) {
			return corrupt
		}
		if !isDigest(z.Typed) || len(z.Inputs) > 2 || len(z.Inputs) == 0 && (z.Transform != nil || !isDigest(z.Raw)) || len(z.Inputs) > 0 && (z.Transform == nil || z.Raw != "") {
			return corrupt
		}
		if s.engine.CheckReader(z.Schema.Format) != nil {
			return fail(422, "BLOCKED", "The source reader is unavailable.")
		}
		if len(z.Schema.Columns) == 0 || len(z.Schema.Columns) > s.store.Limits.Columns {
			return fail(422, "BLOCKED", "The source width is outside the current installation limits.")
		}
		if len(z.Inputs) > 0 {
			steps, _ := z.Transform["steps"].([]any)
			if z.Schema.Format != "parquet" || len(z.Transform) != 1 || len(steps) == 0 || len(steps) > 32 || len(z.Inputs) == 2 && z.Inputs[0] == z.Inputs[1] {
				return corrupt
			}
		}
		for _, j := range z.Inputs {
			if j < 0 || j >= i {
				return corrupt
			}
			referenced[j] = true
		}
		r := z.Citation
		if !validRights(r) || !r.Results || !r.Metadata || r.Audience != m.Audience || m.Mode == "full" && (!r.Originals || !r.Rows) {
			return fail(422, "BLOCKED", "The supplied rights do not permit this replay.")
		}
		g[i] = node{Version: Version{Table: Table{Schema: z.Schema, Typed: z.Typed, Quality: Map{"implementation": z.Implementation}}, Transform: z.Transform}, parents: z.Inputs}
		if z.Raw != "" {
			name := sourceLabel(i, z.Schema)
			if name == "" {
				return fail(422, "BLOCKED", "The source reader is unavailable.")
			}
			g[i].Raw.ID = "source"
			g[i].Raw.SHA = z.Raw
			if m.Mode == "full" {
				originals[name] = z.Raw
				order = append(order, name)
			}
		}
	}
	format := g[len(g)-1].Table.Schema.Format
	if !validTargets(x.Environment, format) || slices.Contains(referenced[:len(referenced)-1], false) {
		return corrupt
	}
	fingerprints := map[string]string{}
	g.fingerprint(fingerprints, x.Plan.Recipe, x.Environment)
	for k, v := range fingerprints {
		if v != ref.Hashes[k] {
			return corrupt
		}
	}
	if m.Mode == "full" && ref.Hashes["diagnostics"] != Sum(nil) && g[len(g)-1].Table.Schema.Format != "csv@1.0.0" {
		originals["diagnostics.jsonl"] = ref.Hashes["diagnostics"]
		order = append(order, "diagnostics.jsonl")
	}
	order = append(order, "recipe.json", "result.json", "environment.json")
	if len(order) != len(m.Parts) {
		return corrupt
	}
	var size int64
	for i, p := range m.Parts {
		if p.Label != order[i] {
			return corrupt
		}
		if b, known := expected[p.Label]; known && Sum(b) == p.SHA && int64(len(b)) == p.Bytes {
			delete(expected, p.Label)
			continue
		}
		if hash, known := originals[p.Label]; known && hash == p.SHA && p.Bytes > 0 && p.Bytes <= s.store.Limits.Source {
			size += p.Bytes
			delete(originals, p.Label)
			continue
		}
		return corrupt
	}
	if len(expected)+len(originals) != 0 {
		return corrupt
	}
	if size > s.store.Limits.Saved {
		return fail(422, "BLOCKED", "Originals exceed this library's total capacity.")
	}
	if f := g.review().fault(); f != nil {
		return problem(f)
	}
	if f := savedSelection(g[len(g)-1].Table.Schema, x.Plan.Recipe); f != nil {
		return problem(f)
	}
	if f := savedLevels(g[len(g)-1].Table.Schema, x.Plan.Recipe, x.Environment["numericLevels"]); f != nil {
		return problem(f)
	}
	if !s.installed(x.Plan.Recipe, g[len(g)-1].Table.Schema.Format) {
		return fail(422, "BLOCKED", "A required method version is unavailable.")
	}
	return ok(reviewEnvironment(s.env, x.Environment, format, Map{"originalBytes": size, "sources": len(x.Plan.Sources)}))
}

func (s *Service) replay(c *call) answer {
	if !c.p.has("data:read") || !c.p.has("run:read") || !c.p.has("methods:read") {
		return denied()
	}
	var x Replay
	if !c.decode(&x) {
		return invalid()
	}
	checked := s.inspect(x)
	if checked.status != 200 || strings.HasSuffix(c.r.URL.Path, "/inspect") {
		return checked
	}
	incomplete := fail(422, "INCOMPLETE", "Import the reviewed inputs first.")
	different := fail(422, "DIFFERENT", "Compare acquisition records, source bytes, schema, transformations and typed digests.")
	g, e := s.lineage(c.p, x.Version)
	if e != nil {
		return incomplete
	}
	if f := g.checkLimits(s.store.Limits); f != nil {
		return problem(f)
	}
	if len(x.Manifest.FileReceipts) > 0 && !c.p.has("catalog:read") {
		return denied()
	}
	if len(g) != len(x.Plan.Sources) || !x.Manifest.matchesReceipts(g) {
		return different
	}
	lengths := map[string]int64{}
	for _, part := range x.Manifest.Parts {
		lengths[part.Label] = part.Bytes
	}
	for i, w := range g {
		z := x.Plan.Sources[i]
		if z.Raw != w.Raw.SHA || z.Typed != w.Table.Typed || Digest(z.Schema) != Digest(w.Table.Schema) || !slices.Equal(z.Inputs, w.parents) || Digest(z.Transform) != Digest(w.Transform) {
			return different
		}
		if w.Raw.ID != "" {
			if x.Manifest.Mode == "full" && lengths[sourceLabel(i, w.Table.Schema)] != w.Raw.Bytes || !s.store.Valid(w.Raw) {
				return fail(422, "CORRUPT", "Original lengths or checksums do not match.")
			}
		}
	}
	v := g[len(g)-1].Version
	if x.DiagnosticDraft != "" {
		var u Draft
		if !c.p.has("data:write") || x.Manifest.Mode != "full" || !s.get(c, x.DiagnosticDraft, "draft", &u) || u.Dataset != v.Dataset {
			return incomplete
		}
		if u.Raw.Bytes != lengths["diagnostics.jsonl"] || u.Raw.SHA != x.Reference.Hashes["diagnostics"] || !s.store.Valid(u.Raw) {
			return fail(422, "CORRUPT", "Verify the diagnostic reference.")
		}
	}
	tag := s.ticket(c, x)
	if strings.HasSuffix(c.r.URL.Path, "/preview") {
		c.tag(tag)
		return ok(reviewEnvironment(g.environment(s.env, true), x.Environment, v.Table.Schema.Format, Map{"version": v.ID, "recipe": x.Plan.Recipe, "cache": false}))
	}
	if !c.match(tag) {
		return stale()
	}
	return s.submit(c, v, x.Plan.Recipe, &x.Reference, x.DiagnosticDraft, "")
}
