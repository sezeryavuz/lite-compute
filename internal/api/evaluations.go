// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bufio"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"hash"
	"io"
	"maps"
	"math"
	"net/url"
	"os"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Distribution diagnostics are saved evaluations, not observations sampled
// from the fitted law. Match source positions, never offsets within two
// filtered sets. Retain one record per stream and only the requested page.
const distributionLimit = 10000

func evaluationComparable(a, b *Run, v, w *Version) bool {
	if a.Dataset == "" || a.Dataset != b.Dataset || Digest(v.Origin) != Digest(w.Origin) ||
		Digest(v.Table.Schema) != Digest(w.Table.Schema) || Digest(a.Environment) != Digest(b.Environment) {
		return false
	}
	settings := func(recipe Map) string {
		m := maps.Clone(recipe)
		for _, key := range []string{"where", "missing", "exploratory"} {
			delete(m, key)
		}
		return Digest(m)
	}
	if settings(a.Recipe) != settings(b.Recipe) {
		return false
	}
	for _, r := range []*Run{a, b} {
		d, _ := r.Recipe["design"].(Map)
		if r.Recipe["method"] != implementation("distribution") || r.Membership.ID == "" ||
			d["unitKey"] != nil || d["kind"] == "paired" || CheckThresholds(v.Table.Schema, r.Recipe) != nil ||
			savedLevels(v.Table.Schema, r.Recipe, r.Environment["numericLevels"]) != nil {
			return false
		}
	}
	for _, name := range changes(a.Result.Hashes, b.Result.Hashes, false) {
		switch name {
		case "raw", "sourceValues", "typed", "core", "estimates", "summary", "diagnostics", "warnings",
			"predicate", "missing", "selected", "used", "counts", "exclusions", "uncertainty", "recipe":
		default:
			return false
		}
	}
	return true
}

func evaluationFunction(family, op string) string {
	switch family {
	case "norm", "t", "chisq", "f", "binom", "pois":
	default:
		return ""
	}
	switch op {
	case "quantile":
		return "ppf"
	case "survival":
		return "sf"
	case "cdf":
		return "cdf"
	case "density":
		if family == "binom" || family == "pois" {
			return "pmf"
		}
		return "pdf"
	}
	return ""
}

const unresolvedTail = "Tail unresolved at this precision"

// Preserve the distinction between a zero at a support boundary, a zero
// quantile, a positive result stored on a log scale and an unresolved tail.
func evaluationFields(row Map, family, fn string) bool {
	x, valid := row["input"].(float64)
	value, present := row["value"]
	if !valid || !present || math.IsNaN(x) || math.IsInf(x, 0) {
		return false
	}
	ell, hasLog := row["logValue"].(float64)
	if hasLog && (math.IsNaN(ell) || math.IsInf(ell, 0)) {
		return false
	}
	y, number := value.(float64)
	if number && (math.IsNaN(y) || math.IsInf(y, 0)) {
		return false
	}
	count := family == "pois" || family == "binom"
	nonnegative := count || family == "chisq" || family == "f"
	support := func(z float64) bool {
		if nonnegative && z < 0 {
			return false
		}
		return !count || z == math.Trunc(z) && z <= 1<<53
	}
	if fn == "ppf" {
		return x > 0 && x < 1 && number && support(y) && len(row) == 3
	}
	if !support(x) {
		return false
	}
	if value == nil {
		return len(row) == 5 && row["reason"] == "Below normal binary64 range" && hasLog && ell <= math.Log(0x1p-1022) ||
			len(row) == 4 && row["reason"] == unresolvedTail
	}
	if !number || y < 0 || fn != "pdf" && y > 1 {
		return false
	}
	if y == 0 {
		return len(row) == 4 && row["boundary"] == true
	}
	return len(row) == 3 || len(row) == 4 && hasLog && (fn == "pdf" || ell <= 0)
}

type evaluationStream struct {
	r             *Run
	used          []byte
	fn, family    string
	values        []any
	source        *io.LimitedReader
	hash          hash.Hash
	scanner       *bufio.Scanner
	count, record int
	row           Map
}

func newEvaluationStream(in io.Reader, r *Run, used []byte, fn string) *evaluationStream {
	c := r.Result.Counts
	e := r.Result.Estimates
	values, ok := e["values"].([]any)
	family, _ := r.Recipe["distribution"].(string)
	op, _ := r.Recipe["operation"].(string)
	if !ok || fn == "" || fn != evaluationFunction(family, op) || e["operation"] != fn || e["distribution"] != family ||
		Digest(e["parameters"]) != Digest(r.Recipe["parameters"]) ||
		c.Used < 1 || c.Used > distributionLimit || c.Total < c.Used || e["n"] != float64(c.Used) ||
		e["previewLimit"] != float64(40) || len(values) != min(40, c.Used) ||
		len(r.Result.Diagnostics) != len(values) || !canonicalMask(used, c.Total) || population(used) != c.Used ||
		r.Detail.Bytes < 1 || r.Detail.Bytes > 4*MiB || r.Detail.SHA != r.Result.Hashes["diagnostics"] {
		return nil
	}
	s := &evaluationStream{r: r, used: used, fn: fn, family: family, values: values, hash: sha256.New(), source: &io.LimitedReader{R: in, N: r.Detail.Bytes + 1}}
	s.scanner = bufio.NewScanner(io.TeeReader(s.source, s.hash))
	s.scanner.Buffer(nil, 1024)
	return s
}

func (s *evaluationStream) advance(ctx context.Context) bool {
	if ctx.Err() != nil {
		return false
	}
	if !s.scanner.Scan() {
		s.row = nil
		return s.count == s.r.Result.Counts.Used && s.scanner.Err() == nil && s.source.N == 1 &&
			hex.EncodeToString(s.hash.Sum(nil)) == s.r.Detail.SHA
	}
	var row Map
	if s.count >= s.r.Result.Counts.Used || Decode(s.scanner.Bytes(), &row) != nil {
		return false
	}
	rec, ok := row["record"].(float64)
	if !ok || rec <= float64(s.record) || rec > float64(s.r.Result.Counts.Total) ||
		rec != math.Trunc(rec) || !evaluationFields(row, s.family, s.fn) {
		return false
	}
	index := int(rec) - 1
	if s.used[index/8]&(1<<(index%8)) == 0 {
		return false
	}
	if s.count < len(s.values) && (Digest(s.r.Result.Diagnostics[s.count]) != Digest(row) ||
		row["value"] != s.values[s.count]) {
		return false
	}
	s.count++
	s.record = int(rec)
	s.row = row
	return true
}

type evaluationPage struct {
	Shared        int   `json:"shared"`
	ReferenceOnly int   `json:"referenceOnly"`
	CurrentOnly   int   `json:"currentOnly"`
	InputChanges  int   `json:"inputChanges"`
	OutputChanges int   `json:"outputChanges"`
	Unresolved    int   `json:"unresolved"`
	Total         int   `json:"total"`
	Offset        int   `json:"offset"`
	Limit         int   `json:"limit"`
	Items         []Map `json:"items"`
}

func (p *evaluationPage) pair(x, y Map) string {
	p.Shared++
	input := x["input"] != y["input"]
	if input {
		p.InputChanges++
	}
	if x["reason"] == unresolvedTail || y["reason"] == unresolvedTail {
		p.Unresolved++
		return "unresolved"
	}
	if x["value"] != y["value"] || x["logValue"] != y["logValue"] || x["boundary"] != y["boundary"] || x["reason"] != y["reason"] {
		p.OutputChanges++
		if input {
			return "both"
		}
		return "output"
	}
	if input {
		return "input"
	}
	return ""
}

func evaluationDifferences(ctx context.Context, left, right *evaluationStream, offset, limit int) *evaluationPage {
	if left == nil || right == nil || !left.advance(ctx) || !right.advance(ctx) {
		return nil
	}
	p := &evaluationPage{Offset: offset, Limit: limit, Items: []Map{}}
	for left.row != nil || right.row != nil {
		var before, after any
		var change string
		record := left.record
		switch {
		case right.row == nil || left.row != nil && record < right.record:
			before, change = left.row, "reference_only"
			p.ReferenceOnly++
		case left.row == nil || record > right.record:
			record, after, change = right.record, right.row, "current_only"
			p.CurrentOnly++
		default:
			before, after, change = left.row, right.row, p.pair(left.row, right.row)
		}
		if change != "" {
			if p.Total >= offset && len(p.Items) < limit {
				p.Items = append(p.Items, Map{"record": record, "change": change, "before": before, "after": after})
			}
			p.Total++
		}
		// Finish both streams and verify their digests even for an empty
		// page or an early hit. No partial result escapes a failed scan.
		if before != nil && !left.advance(ctx) || after != nil && !right.advance(ctx) {
			return nil
		}
	}
	return p
}

func (s *Service) evaluationChanges(c *call) answer {
	if !c.p.has("data:read") {
		return denied()
	}
	q, err := url.ParseQuery(c.r.URL.RawQuery)
	offset, limit, valid := c.page()
	if err != nil || !valid || offset > MaxJSONInteger || len(q["with"]) != 1 || q.Get("with") == "" {
		return invalid()
	}
	for k := range q {
		if k != "offset" && k != "limit" && k != "with" {
			return invalid()
		}
	}
	var a, b Run
	var v, w Version
	if !s.get(c, c.id(), "run", &a) || !s.get(c, q.Get("with"), "run", &b) ||
		!s.get(c, a.Version, "version", &v) || !s.get(c, b.Version, "version", &w) {
		return hidden()
	}
	unavailable := fail(422, "UNAVAILABLE", "Choose two saved distribution runs in one study with matching inputs, settings, units and implementation.")
	if !evaluationComparable(&a, &b, &v, &w) {
		return unavailable
	}
	if !s.queue.acquire("csv", "") {
		return busy()
	}
	defer s.queue.release("csv", "")
	ctx, done := s.watch(c, a.ID, b.ID)
	defer done()
	family, _ := a.Recipe["distribution"].(string)
	op, _ := a.Recipe["operation"].(string)
	fn := evaluationFunction(family, op)
	unit, _ := a.Result.Estimates["unit"].(string)
	if fn == "" || unit == "" || b.Result.Estimates["unit"] != unit {
		return storage()
	}
	checked := map[string]Object{}
	var streams [2]*evaluationStream
	var source string
	for i, r := range []*Run{&a, &b} {
		if ctx.Err() != nil {
			return hidden()
		}
		n := r.Result.Counts.Total
		if n < 1 || n > Profiles[s.store.Limits.Profile].Rows || n != [2]int{v.Table.Rows, w.Table.Rows}[i] ||
			r.Detail.ID == "" || r.Detail.Bytes < 1 || r.Detail.Bytes > 4*MiB || r.Membership.Bytes != int64(maskSize(n)*2) {
			return storage()
		}
		_, identity, unsafe, err := s.compareGraph(c.p, *r, "", checked)
		if err != nil {
			return problem(err)
		}
		if unsafe || i > 0 && source != identity {
			return unavailable
		}
		source = identity
		masks, err := regularBytes(s.store.Path(r.Membership), r.Membership.Bytes)
		if err != nil || Sum(masks) != r.Membership.SHA || !validMembership(masks, &r.Result, false, false) {
			return storage()
		}
		file, err := os.Open(s.store.Path(r.Detail))
		if err != nil {
			return storage()
		}
		defer file.Close()
		streams[i] = newEvaluationStream(file, r, masks[maskSize(n):], fn)
	}
	page := evaluationDifferences(ctx, streams[0], streams[1], offset, limit)
	if ctx.Err() != nil || !s.auth.valid(c.p) || !s.allowed(c.p, a.ID) || !s.allowed(c.p, b.ID) {
		return hidden()
	}
	if page == nil {
		return storage()
	}
	return ok(struct {
		*evaluationPage
		Runs         [2]string `json:"runs"`
		Versions     [2]string `json:"versions"`
		SHA          [2]string `json:"sha256"`
		Evaluated    [2]int    `json:"evaluated"`
		Alignment    string    `json:"alignment"`
		Method       string    `json:"method"`
		Distribution string    `json:"distribution"`
		Operation    string    `json:"operation"`
		Unit         string    `json:"unit"`
	}{
		evaluationPage: page, Runs: [2]string{a.ID, b.ID}, Versions: [2]string{a.Version, b.Version},
		SHA: [2]string{a.Detail.SHA, b.Detail.SHA}, Evaluated: [2]int{a.Result.Counts.Used, b.Result.Counts.Used},
		Alignment: "ordinal", Method: implementation("distribution"), Distribution: family, Operation: op, Unit: unit,
	})
}
