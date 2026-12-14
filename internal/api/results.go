// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"io"
	"net/url"
	"slices"
	"strconv"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/verification"
)

// A historical receipt may be requested without data access. Return an
// advisory without revealing the column name, threshold or original rows.
func savedSelection(schema Schema, recipe Map) *Fault {
	if CheckThresholds(schema, recipe) == nil {
		return nil
	}
	return Fail("FILTER_REVIEW", "An earlier filter used a rounded threshold. Inspect the saved selection and run again with a reviewed limit before replay or export.")
}

// NumericLevels binds the equality rule for floating groups and outcomes.
// A historical aggregate cannot establish the signs of all contributing
// zeros. Restrict review to the roles that used printed levels.
const NumericLevels = "equal-zero@1"

func usesFloatLevels(schema Schema, recipe Map) bool {
	group, _ := recipe["group"].(string)
	method, _ := recipe["method"].(string)
	name, _, _ := strings.Cut(method, "@")
	var response string
	switch name {
	case "frequency", "wilson", "chi_square", "fisher":
		response, _ = recipe["response"].(string)
	}
	for _, field := range schema.Columns {
		if field.Type == "float64" && field.ID != "" && (field.ID == group || field.ID == response) {
			return true
		}
	}
	return false
}

func savedLevels(schema Schema, recipe Map, marker any) *Fault {
	if marker == NumericLevels || !usesFloatLevels(schema, recipe) {
		return nil
	}
	return Fail("LEVEL_REVIEW", "An earlier calculation could separate positive and negative numeric zero. Review the groups and outcomes and run again before replay or export.")
}

func (s *Service) run(c *call) answer {
	var r Run
	if !s.get(c, c.id(), "run", &r) {
		return hidden()
	}
	g, err := s.lineage(c.p, r.Version)
	if err != nil {
		return problem(err)
	}
	hold := g.review()
	schema := g[len(g)-1].Table.Schema
	filter := savedSelection(schema, r.Recipe)
	levels := savedLevels(schema, r.Recipe, r.Environment["numericLevels"])
	if !c.p.has("data:read") {
		if f := hold.fault(); f != nil {
			return problem(f)
		}
		if filter != nil {
			return problem(filter)
		}
		if levels != nil {
			return problem(levels)
		}
		return ok(receipt(r))
	}
	sampling := reviewSampling(r)
	if hold.fault() != nil || sampling || filter != nil || levels != nil {
		return ok(heldRun{Run: r, preparationReview: hold, ReviewSampling: sampling, ReviewFilter: filter != nil, ReviewLevels: levels != nil})
	}
	return ok(r)
}
func (s *Service) details(c *call) answer {
	var r Run
	if !c.p.has("run:read") || !s.get(c, c.id(), "run", &r) {
		return hidden()
	}
	q, err := url.ParseQuery(c.r.URL.RawQuery)
	off, limit, yes := c.page()
	if err != nil || !yes || off > MaxJSONInteger || q.Has("view") && (len(q["view"]) != 1 || q.Get("view") != "page") {
		return invalid()
	}
	for key := range q {
		if key != "limit" && key != "offset" && key != "view" {
			return invalid()
		}
	}
	ctx, done := s.watch(c, r.ID)
	defer done()
	if ctx.Err() != nil {
		return hidden()
	}
	if r.Detail.SHA != r.Result.Hashes["diagnostics"] {
		return storage()
	}
	lines, total, err := s.store.ReadLines(ctx, r.Detail, off, limit)
	if ctx.Err() != nil {
		return hidden()
	}
	if err == ErrLineSize {
		return fail(422, "PAGE_LIMIT", "One diagnostic row exceeds the display limit. Review an authorized full export.")
	}
	if err != nil {
		return storage()
	}
	// Existing clients receive exactly the items-only envelope. Never
	// truncate that page without a continuation signal.
	page := q.Has("view")
	if !page && len(lines) < limit && off+len(lines) < total {
		return fail(422, "PAGE_LIMIT", "Request fewer diagnostic rows or use view=page and follow nextOffset.")
	}
	var rule *reviewRule
	method, _ := r.Recipe["method"].(string)
	kind, _, _ := strings.Cut(method, "@")
	if kind == "ols1" || kind == "linear" || kind == "hc3" {
		var valid bool
		rule, valid = fitReviewRule(&r, kind == "ols1")
		if !valid || total != r.Result.Counts.Used {
			return storage()
		}
	}
	items := make([]Map, len(lines))
	for i, line := range lines {
		if ctx.Err() != nil {
			return hidden()
		}
		if Decode(line, &items[i]) != nil || items[i] == nil {
			return storage()
		}
		if rule != nil {
			if _, _, valid := rule.check(items[i]); !valid {
				return storage()
			}
		}
	}
	reply := Map{"items": items}
	if page {
		reply["run"] = r.ID
		reply["version"] = r.Version
		reply["method"] = r.Recipe["method"]
		reply["sha256"] = r.Detail.SHA
		reply["offset"] = off
		reply["limit"] = limit
		reply["total"] = total
		if next := off + len(items); next < total {
			reply["nextOffset"] = next
		}
		reply["pageSha256"] = Digest(reply)
	}
	if ctx.Err() != nil || !s.auth.valid(c.p) || !s.allowed(c.p, r.ID) {
		return hidden()
	}
	return ok(reply)
}

var layers = []string{"raw", "parser", "schema", "units", "categories", "nulls", "sourceValues", "transform", "typed", "mapping", "predicate", "missing", "selected", "used", "counts", "exclusions", "design", "contrast", "formula", "method", "uncertainty", "recipe", "environment", "core", "estimates", "summary", "diagnostics", "warnings"}

func changes(a, b map[string]string, env bool) []string {
	var result []string
	for _, k := range layers {
		if a[k] != b[k] || k == "environment" && env {
			result = append(result, k)
		}
	}
	return result
}
func verify(ref Reference, r Run, diagnostics Map) Map {
	current := Digest(r.Environment)
	changed := changes(ref.Hashes, r.Result.Hashes, ref.Environment != current)
	report := Map{"state": "exact match", "first": "", "differences": changed, "cache": false, "environmentChanged": ref.Environment != current}
	if ref.Environment != current {
		report["environmentDigests"] = []string{ref.Environment, current}
	}
	if len(changed) == 0 {
		return report
	}
	report["first"] = changed[0]
	if slices.Equal(changed, []string{"environment"}) {
		return report
	}
	report["state"] = "different"
	for _, k := range changed {
		switch k {
		case "environment", "core", "estimates", "summary", "diagnostics":
		default:
			return report
		}
	}
	method := r.Recipe["method"]
	if ref.Summary || method == "ols1@1.0.0" || method == "summary@1.0.0" {
		return report
	}
	// A digest alone can establish exact equality, never numerical closeness.
	comparison := verification.ForRecipe(r.Recipe)
	comparison.Compare("estimates", ref.Estimates, r.Result.Estimates)
	report["estimates"] = comparison
	if diagnostics != nil {
		report["diagnostics"] = diagnostics
	}
	if comparison.Failed != 0 || slices.Contains(changed, "core") != (comparison.Changed > 0) || slices.Contains(changed, "estimates") != (comparison.Changed > 0) {
		return report
	}
	if slices.Contains(changed, "diagnostics") {
		if diagnostics == nil {
			report["reason"] = "Supply full reference diagnostics for a numerical comparison."
			return report
		}
		if !verification.ValidDiagnostics(diagnostics, r.Recipe, r.Result.Counts.Total) || diagnostics["failed"] != float64(0) {
			return report
		}
	} else if comparison.Changed == 0 {
		return report
	}
	if slices.Contains(r.Result.Warnings, "SCALED_CONDITION") {
		return report
	}
	report["state"] = "within tolerance"
	return report
}

func (s *Service) compare(c *call) answer {
	params, err := url.ParseQuery(c.r.URL.RawQuery)
	study := params.Has("match")
	if err != nil || len(params["with"]) != 1 || len(params) > 2 || len(params) == 2 && !study {
		return invalid()
	}
	if study && (len(params["match"]) != 1 || params.Get("match") != "study") {
		return invalid()
	}
	var a, b Run
	if !s.get(c, c.id(), "run", &a) || !s.get(c, params.Get("with"), "run", &b) {
		return hidden()
	}
	if !c.p.has("data:read") {
		return denied()
	}
	var v, w Version
	if !s.get(c, a.Version, "version", &v) || !s.get(c, b.Version, "version", &w) {
		return hidden()
	}
	if !s.queue.acquire(v.Table.Schema.Format, "") {
		return busy()
	}
	defer s.queue.release(v.Table.Schema.Format, "")
	checked := map[string]Object{}
	key, visit := comparisonFields(a, b, study)
	g, source1, unsafeLeft, err := s.compareGraph(c.p, a, visit, checked)
	if err != nil {
		return problem(err)
	}
	h, source2, unsafeRight, err := s.compareGraph(c.p, b, visit, checked)
	if err != nil {
		return problem(err)
	}
	if !s.auth.valid(c.p) || !s.allowed(c.p, a.ID) || !s.allowed(c.p, b.ID) {
		return hidden()
	}
	changes := changes(a.Result.Hashes, b.Result.Hashes, Digest(a.Environment) != Digest(b.Environment))
	if source1 != source2 {
		changes = append([]string{"sourceIdentity"}, changes...)
	}
	first := ""
	if len(changes) > 0 {
		first = changes[0]
	}
	edits := []Map{}
	for i := 0; i < min(len(v.Table.Sample), len(w.Table.Sample)); i++ {
		for j := 0; j < min(len(v.Table.Sample[i]), len(w.Table.Sample[i])); j++ {
			if v.Table.Schema.Columns[j].ID != w.Table.Schema.Columns[j].ID {
				continue
			}
			x, y := v.Table.Sample[i][j], w.Table.Sample[i][j]
			if len(edits) < 64 && Digest(x) != Digest(y) {
				edits = append(edits, Map{"record": i + 1, "column": v.Table.Schema.Columns[j].ID, "before": x, "after": y})
			}
		}
	}
	response := Map{"lineage": [][]Map{g, h}, "first": first, "differences": changes, "before": a.Result.Estimates, "after": b.Result.Estimates,
		"versions": []string{a.Version, b.Version}, "methods": []any{a.Recipe["method"], b.Recipe["method"]},
		"counts": []Counts{a.Result.Counts, b.Result.Counts}, "exclusions": []Map{a.Result.Exclusions, b.Result.Exclusions},
		"warnings": [][]string{a.Result.Warnings, b.Result.Warnings},
		"recipes":  []Map{a.Recipe, b.Recipe}, "schemas": []Schema{v.Table.Schema, w.Table.Schema}, "sampleEdits": edits,
		"basis": "Source ordinals in preview only. Compare unique IDs before attributing a change."}
	if study && a.Recipe["method"] == implementation("distribution") && b.Recipe["method"] == a.Recipe["method"] {
		// Bind every evaluation page to both files checked by this comparison.
		response["diagnosticDigests"] = [2]string{a.Detail.SHA, b.Detail.SHA}
	}
	if CheckThresholds(v.Table.Schema, a.Recipe) != nil || CheckThresholds(w.Table.Schema, b.Recipe) != nil {
		response["reviewFilter"] = true
	}
	if savedLevels(v.Table.Schema, a.Recipe, a.Environment["numericLevels"]) != nil || savedLevels(w.Table.Schema, b.Recipe, b.Environment["numericLevels"]) != nil {
		response["reviewLevels"] = true
	}
	if reviewSampling(a) || reviewSampling(b) {
		response["reviewSampling"] = true
	}
	if a.Environment["blasTargets"] != nil || b.Environment["blasTargets"] != nil {
		response["blasTargets"] = []any{a.Environment["blasTargets"], b.Environment["blasTargets"]}
	}
	for _, flag := range []string{"reviewUnits", "reviewKeys", "reviewSpread", "reviewAnnotations"} {
		if g[len(g)-1][flag] == true || h[len(h)-1][flag] == true {
			response[flag] = true
		}
	}
	sameExact := v.Table.Schema.Format == "csv@1.0.0" && w.Table.Schema.Format == "csv@1.0.0"
	comparable := sameExact || v.Material.ID != "" && w.Material.ID != ""
	if comparable && v.Table.Typed == w.Table.Typed {
		response["basis"] = "All typed row digests match. Source spelling, units and selections are checked separately."
	}
	if comparable && v.Table.Typed != w.Table.Typed {
		for _, source := range []*Version{&v, &w} {
			if f := s.engine.CheckReader(source.Table.Schema.Format); f != nil {
				return problem(f)
			}
			if f := source.CheckLimits(s.store.Limits); f != nil {
				return problem(f)
			}
		}
		q := Request{Action: "compare", Schema: v.Table.Schema, Right: &w.Table.Schema, Recipe: Map{"key": key, "unsafeKey": unsafeLeft || unsafeRight, "leftRows": v.Table.Rows, "rightRows": w.Table.Rows}}
		if visit != "" {
			q.Recipe["visit"] = visit
		}
		return s.requestWork(c, []string{a.ID, b.ID}, q, s.store.Path(v.Input()), s.store.Path(w.Input()), func(out Output, _ string) answer {
			if !s.auth.valid(c.p) || !s.allowed(c.p, a.ID) || !s.allowed(c.p, b.ID) {
				return hidden()
			}
			response["rowChanges"] = out.Result.Estimates
			useVisits := study && (pairedOrder(a.Recipe["method"]) || pairedOrder(b.Recipe["method"]))
			response["basis"] = comparisonBasis(out.Result.Estimates["alignment"], useVisits)
			return ok(response)
		})
	}
	return ok(response)
}

func reviewSampling(r Run) bool {
	d, _ := r.Recipe["design"].(Map)
	key, _ := d["unitKey"].(string)
	if key == "" || r.Environment["samplingKeys"] == "nonblank@1" {
		return false
	}
	method, _ := r.Recipe["method"].(string)
	name, _, _ := strings.Cut(method, "@")
	if name == "profile" || r.Recipe["inference"] == true {
		return true
	}
	for _, desc := range catalogue {
		if desc.key == name {
			return desc.design != "descriptive"
		}
	}
	return true
}

func receipt(r Run) Map {
	warnings := r.Result.Warnings
	if reviewSampling(r) {
		// A receipt omits the original design and environment. Add the
		// advisory to this response only. Never alter the saved warnings.
		warnings = append(slices.Clone(warnings), "REVIEW_SAMPLING_KEYS")
	}
	return Map{"run": r.ID, "method": r.Recipe["method"], "counts": r.Result.Counts, "estimates": summaryEstimates(r), "warnings": warnings, "reproducible": false}
}

type part struct {
	Label string `json:"label"`
	SHA   string `json:"sha256"`
	Bytes int64  `json:"bytes"`
}
type manifest struct {
	Format       string        `json:"format"`
	Mode         string        `json:"mode"`
	Audience     string        `json:"audience"`
	Parts        []part        `json:"parts"`
	FileReceipts []fileReceipt `json:"fileReceipts,omitzero"`
}
type export struct {
	ID       string   `json:"id"`
	Run      string   `json:"run"`
	Manifest manifest `json:"manifest"`
}
type payload struct {
	data []byte
	obj  Object
}

func (s *Service) exportRoutes() {
	s.route("POST /runs/{id}/exports/preview", "export:result", s.export)
	s.route("POST /runs/{id}/exports", "export:result", s.export)
	s.route("GET /exports/{id}/bundle", "export:result", s.download)
	s.route("GET /exports/{id}/manifest", "export:result", s.download)
	s.route("GET /exports/{id}/parts/{label}", "export:result", s.download)
	s.route("POST /replays/inspect", "run:create", s.replay)
	s.route("POST /replays/preview", "run:create", s.replay)
	s.route("POST /replays", "run:create", s.replay)
}
func stream(ctx context.Context, c *call, label string, n int64, r io.Reader) answer {
	if ctx.Err() != nil {
		return hidden()
	}
	h := c.w.Header()
	h.Set("Content-Type", "application/octet-stream")
	h.Set("Content-Length", strconv.FormatInt(n, 10))
	h.Set("Content-Disposition", "attachment; filename=\""+label+"\"")
	c.w.WriteHeader(200)
	// A reader that is too slow can have a write already in flight.
	// Check again after each read and before each bounded write. An
	// interrupted transfer cannot satisfy the advertised content length.
	buf := make([]byte, min(int64(64*1024), n))
	for n > 0 && ctx.Err() == nil {
		size := min(int64(len(buf)), n)
		if _, e := io.ReadFull(r, buf[:size]); e != nil || ctx.Err() != nil {
			break
		}
		sent, err := c.w.Write(buf[:size])
		if err != nil || int64(sent) != size {
			break
		}
		n -= size
	}
	return answer{}
}
