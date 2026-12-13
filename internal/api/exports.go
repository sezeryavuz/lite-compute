// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bytes"
	"database/sql"
	"fmt"
	"os"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type source struct {
	Schema    Schema `json:"schema"`
	Raw       string `json:"sha256"`
	Typed     string `json:"typed"`
	Citation  Rights `json:"rights"`
	Transform Map    `json:"transform,omitempty"`
	Inputs    []int  `json:"inputs,omitempty"`
}
type plan struct {
	Recipe  Map      `json:"recipe"`
	Sources []source `json:"sources"`
}

func (s *Service) packageRun(c *call, r Run, mode, audience string) (manifest, map[string]payload, error) {
	m := manifest{Format: "litecompute@1", Mode: mode, Audience: audience}
	parts := map[string]payload{}
	denied := fmt.Errorf("rights")
	if !c.p.has("run:read") || !s.allowed(c.p, r.ID) || audience == "" {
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
	if mode == "receipt" {
		add("result.json", receipt(r))
		return m, parts, nil
	}
	p := plan{Recipe: r.Recipe}
	indices := map[string]int{}
	var walk func(string) (int, error)
	walk = func(id string) (int, error) {
		if i, ok := indices[id]; ok {
			return i, nil
		}
		var v Version
		if !s.get(c, id, "version", &v) {
			return 0, ErrInvisible
		}
		d, e := Data(s.store.DB, v.Dataset)
		if e != nil {
			return 0, e
		}
		x := source{Schema: v.Table.Schema, Raw: v.Raw.SHA, Typed: v.Table.Typed, Citation: d.Rights, Transform: v.Transform}
		for _, parent := range v.Inputs {
			i, e := walk(parent)
			if e != nil {
				return 0, e
			}
			x.Inputs = append(x.Inputs, i)
		}
		i := len(p.Sources)
		if i >= 64 {
			return 0, denied
		}
		p.Sources = append(p.Sources, x)
		indices[id] = i
		if mode == "full" && v.Raw.ID != "" {
			ext := strings.Split(v.Table.Schema.Format, "@")[0]
			if ext != "csv" && ext != "tsv" && ext != "json" && ext != "jsonl" && ext != "parquet" {
				return 0, denied
			}
			name := fmt.Sprintf("source-%02d.%s", i+1, ext)
			m.Parts = append(m.Parts, part{name, v.Raw.SHA, v.Raw.Bytes})
			parts[name] = payload{obj: v.Raw}
		}
		return i, nil
	}
	if _, e := walk(r.Version); e != nil {
		return m, nil, e
	}
	add("recipe.json", p)
	estimates := r.Result.Estimates
	if mode == "recipe" {
		estimates = summaryEstimates(r)
	}
	add("result.json", Reference{Hashes: r.Result.Hashes, Environment: Digest(r.Environment), Estimates: estimates})
	add("environment.json", r.Environment)
	return m, parts, nil
}
func (s *Service) export(c *call) answer {
	var r Run
	if !s.get(c, c.id(), "run", &r) {
		return hidden()
	}
	var x struct {
		Mode     string `json:"mode"`
		Audience string `json:"audience"`
	}
	if !c.decode(&x) || x.Mode != "receipt" && x.Mode != "recipe" && x.Mode != "full" {
		return invalid()
	}
	m, _, e := s.packageRun(c, r, x.Mode, x.Audience)
	if e != nil {
		return denied()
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
	e = s.store.Tx(func(tx *sql.Tx) error {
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
	m, parts, e := s.packageRun(c, r, ex.Manifest.Mode, ex.Manifest.Audience)
	if e != nil || Digest(m) != Digest(ex.Manifest) {
		return denied()
	}
	label := c.r.PathValue("label")
	if label == "" {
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
		return stream(c, label, item.obj.Bytes, f)
	}
	return stream(c, label, int64(len(item.data)), bytes.NewReader(item.data))
}

type Replay struct {
	Manifest    manifest  `json:"manifest"`
	Checksums   string    `json:"checksums"`
	Version     string    `json:"version"`
	Plan        plan      `json:"plan"`
	Reference   Reference `json:"reference"`
	Environment Map       `json:"environment"`
}

func (s *Service) replay(c *call) answer {
	if !c.p.has("data:read") || !c.p.has("run:read") {
		return denied()
	}
	var x Replay
	if !c.decode(&x) {
		return invalid()
	}
	if !s.installed(x.Plan.Recipe) {
		return fail(422, "BLOCKED", "A required method version is unavailable.")
	}
	m := x.Manifest
	if m.Mode == "receipt" || len(x.Plan.Sources) == 0 {
		return fail(422, "INCOMPLETE", "A receipt has no reproducible inputs.")
	}
	if m.Format != "litecompute@1" || m.Mode != "full" && m.Mode != "recipe" {
		return fail(422, "BLOCKED", "Use a compatible reader.")
	}
	corrupt := fail(422, "CORRUPT", "Verify all checksums against a trusted copy.")
	if x.Checksums != string(checks(m)) || Digest(x.Environment) != x.Reference.Environment {
		return corrupt
	}
	var v Version
	if !s.get(c, x.Version, "version", &v) {
		return fail(422, "INCOMPLETE", "Import the reviewed sources first.")
	}
	expected := map[string][]byte{"recipe.json": Canon(x.Plan), "result.json": Canon(x.Reference), "environment.json": Canon(x.Environment)}
	actual := map[string]Object{}
	var walk func(int, Version) bool
	walk = func(i int, w Version) bool {
		if i < 0 || i >= len(x.Plan.Sources) {
			return false
		}
		z := x.Plan.Sources[i]
		if z.Raw != w.Raw.SHA || z.Typed != w.Table.Typed || Digest(z.Schema) != Digest(w.Table.Schema) || len(w.Inputs) != len(z.Inputs) || Digest(z.Transform) != Digest(w.Transform) {
			return false
		}
		if w.Raw.ID != "" {
			if !s.store.Valid(w.Raw) {
				return false
			}
			if m.Mode == "full" {
				actual[fmt.Sprintf("source-%02d.%s", i+1, strings.Split(w.Table.Schema.Format, "@")[0])] = w.Raw
			}
		}
		for k, id := range w.Inputs {
			var parent Version
			if z.Inputs[k] >= i || !s.get(c, id, "version", &parent) || !walk(z.Inputs[k], parent) {
				return false
			}
		}
		return true
	}
	if !walk(len(x.Plan.Sources)-1, v) {
		return fail(422, "DIFFERENT", "Compare source bytes, schema, transformations and typed digests.")
	}
	for _, p := range m.Parts {
		if b, ok := expected[p.Label]; ok && Sum(b) == p.SHA && int64(len(b)) == p.Bytes {
			delete(expected, p.Label)
			continue
		}
		if obj, ok := actual[p.Label]; ok && obj.SHA == p.SHA && obj.Bytes == p.Bytes {
			delete(actual, p.Label)
			continue
		}
		return corrupt
	}
	if len(actual)+len(expected) != 0 {
		return corrupt
	}
	tag := s.ticket(c, x)
	if strings.HasSuffix(c.r.URL.Path, "/preview") {
		c.tag(tag)
		return ok(Map{"version": v.ID, "recipe": x.Plan.Recipe, "cache": false, "environmentChanged": Digest(s.env) != x.Reference.Environment})
	}
	if !c.match(tag) {
		return stale()
	}
	return s.submit(c, v, x.Plan.Recipe, &x.Reference)
}
