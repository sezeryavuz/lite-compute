// SPDX-License-Identifier: Apache-2.0
package api

import (
	"os"
	"strconv"
	"strings"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/provider"
)

func (s *Service) providerRoutes() {
	const prefix = "/settings/providers/zenodo"
	s.route("GET /settings/providers", "owner", s.settings)
	for _, suffix := range []string{"/connect", "/disconnect", "/reset", "/credentials"} {
		s.route("POST "+prefix+suffix, "owner", s.settings)
	}
	s.route("PUT "+prefix+"/limits", "owner", s.settings)
	s.route("PUT "+prefix+"/credentials/{id}", "owner", s.settings)
	s.route("DELETE "+prefix+"/credentials/{id}", "owner", s.settings)
	s.route("POST "+prefix+"/tests/preview", "owner", s.remote)
	s.route("POST "+prefix+"/tests", "owner", s.remote)
	s.route("POST /providers/zenodo/previews", "provider:discover", s.remote)
	s.route("POST /providers/zenodo/searches", "provider:discover", s.remote)
	s.route("GET /providers/zenodo/records/{id}", "provider:discover", s.remote)
	s.route("POST /datasets/{id}/fetches", "provider:fetch", s.remote)
}
func (s *Service) settings(c *call) answer {
	path := c.r.URL.Path
	p := s.providers
	id := c.p.ID
	status := p.Status(id)
	rev := status["revision"].(string)
	if c.r.Method == "GET" {
		c.tag(rev)
		return ok(status)
	}
	switch {
	case strings.Contains(path, "/credentials"):
		defer clear(c.body)
		if status["simulated"] != true || Now()-c.p.Recent > 300 {
			return denied()
		}
		if c.r.Method == "DELETE" {
			if !p.Remove(id, c.id()) {
				return hidden()
			}
			return ok(Map{"configured": false})
		}
		var x struct {
			Secret string `json:"secret"`
		}
		if !c.decode(&x) || x.Secret == "" {
			return invalid()
		}
		key := []byte(x.Secret)
		x.Secret = ""
		defer clear(key)
		view, f := p.Connect(id, c.p.Expires, c.id(), key)
		if f != nil {
			return problem(f)
		}
		return ok(view)
	case strings.HasSuffix(path, "/connect"):
		var x struct {
			Confirm bool `json:"confirm"`
		}
		if !c.decode(&x) || !x.Confirm {
			return denied()
		}
		if _, f := p.Connect(id, c.p.Expires, "", nil); f != nil {
			return problem(f)
		}
	case strings.HasSuffix(path, "/disconnect"):
		p.Disconnect(id)
	case strings.HasSuffix(path, "/reset"):
		if c.r.Header.Get("If-Match") == "" {
			c.tag(rev)
			return ok(Map{"reset": provider.Defaults, "disconnect": true, "retainsUsage": true})
		}
		if !c.match(rev) {
			return stale()
		}
		if err := p.SetAllowance(id, rev, provider.Defaults, true); err != nil {
			return problem(err)
		}
	case strings.HasSuffix(path, "/limits"):
		var l provider.Allowance
		// A PUT replaces every dimension. Require the complete typed object
		// so that omissions and nulls never turn into accidental zeroes.
		if !DecodeOptions(c.body, &l, 9) {
			return invalid()
		}
		if !c.match(rev) {
			return stale()
		}
		if err := p.SetAllowance(id, rev, l, false); err != nil {
			return problem(err)
		}
	default:
		return hidden()
	}
	current := p.Status(id)
	c.tag(current["revision"].(string))
	return ok(current)
}
func (s *Service) remote(c *call) answer {
	path := c.r.URL.Path
	p := s.providers
	var x struct {
		provider.Action
		Confirmation string `json:"confirmation"`
	}
	if c.r.Method == "GET" {
		if len(c.r.Header.Values("X-Confirmation")) != 1 || len(c.r.Header.Values("X-Search-ID")) > 1 || c.r.Header.Get("X-Confirmation") == "" {
			return hidden()
		}
		x.Action = provider.Action{Op: "lookup", Record: c.id(), Search: c.r.Header.Get("X-Search-ID")}
		x.Confirmation = c.r.Header.Get("X-Confirmation")
	} else if len(c.body) > 0 && !c.decode(&x) {
		return invalid()
	}
	if strings.Contains(path, "/tests") {
		x.Op = "test"
	}
	if strings.HasSuffix(path, "/searches") {
		if x.Op != "" && x.Op != "search" {
			return invalid()
		}
		x.Op = "search"
	}
	if strings.HasSuffix(path, "/fetches") {
		if x.Op != "file" || x.Dataset != c.id() {
			return invalid()
		}
	}
	if x.Op == "test" && !c.p.Owner {
		return denied()
	}
	var dataset string
	if x.Op == "file" {
		if !c.p.has("provider:fetch") || !c.p.has("data:write") {
			return denied()
		}
		dataset = x.Dataset
		if dataset == "" || !c.p.sees(dataset) {
			return hidden()
		}
		d, e := catalog.Data(s.store.DB, dataset)
		if e != nil || !c.p.permitted(d) {
			return hidden()
		}
		if !d.Rights.Fetch || d.Rights.Source != "Zenodo" || d.Rights.Version != x.DOI {
			return denied()
		}
		if !s.engine.Columnar() {
			return problem(Fail("READER", "File review and transfer require the columnar component."))
		}
	}
	ctx, done := s.watchInput(c, dataset)
	defer done()
	if ctx.Err() != nil {
		return hidden()
	}
	if strings.HasSuffix(path, "/preview") || strings.HasSuffix(path, "/previews") {
		data, f := p.Review(c.p.ID, c.p.ProviderEpoch, x.Action)
		if f != nil {
			return problem(f)
		}
		return ok(data)
	}
	var transfer *provider.Transfer
	var claim *catalog.Reservation
	if dataset != "" {
		format := x.File.Format()
		if !KnownReader(format) {
			return invalid()
		}
		transfer = p.BeginTransfer(ctx, c.p.ID, c.p.ProviderEpoch)
		if transfer == nil {
			return denied()
		}
		defer transfer.Close()
		ctx = transfer.Context()
		// Admit the reader before charging the preflight or the download.
		if !s.queue.acquire(format, dataset) {
			return busy()
		}
		defer s.queue.release(format, dataset)
		var err error
		claim, err = s.store.ReserveWorker(x.File.ReviewBytes(), format)
		if err != nil {
			return problem(err)
		}
		defer claim.Release()
	}
	budget := func() Map {
		state := p.Status(c.p.ID)
		if !c.p.Owner {
			return provider.ClientBudget(state)
		}
		return state
	}
	data, obj, f := p.Dispatch(ctx, c.p.ID, c.p.ProviderEpoch, x.Confirmation, x.Action, claim)
	if ctx.Err() != nil || !s.auth.valid(c.p) {
		if obj != nil {
			os.Remove(s.store.Path(*obj))
		}
		return hidden()
	}
	if f != nil {
		switch f.Code {
		case "METADATA_LIMIT", "SEARCH_LIMIT", "TRANSFER_LIMIT", "PACING", "GLOBAL_RATE", "SEARCH_RATE", "COOLDOWN", "BYTE_LIMIT", "IN_FLIGHT", "UPSTREAM_LIMIT":
			state := p.Status(c.p.ID)
			if next, ok := state["earliestMs"].(Map)[x.Op].(int64); ok && next > 0 {
				seconds := max(1, (next-state["nowMs"].(int64)+999)/1000)
				c.w.Header().Set("Retry-After", strconv.FormatInt(seconds, 10))
			}
			return answer{429, Map{"error": f, "budget": budget()}}
		case "CONFIRMATION":
			return stale()
		case "RIGHTS", "DISCONNECTED":
			return denied()
		}
		return problem(f)
	}
	if obj != nil {
		return s.checkedTransfer(c, transfer, claim, *obj, x.File.Format(), data)
	}
	data["budget"] = budget()
	return ok(data)
}

// Check the declared reader before attaching the quarantined payload.
// This is a bounded inspection. Import still requires a reviewed schema
// and validation of every record.
func (s *Service) checkedTransfer(c *call, t *provider.Transfer, claim *catalog.Reservation, raw catalog.Object, format string, origin Map) answer {
	attached := false
	defer func() {
		if !attached {
			os.Remove(s.store.Path(raw))
		}
	}()
	if t == nil || claim == nil || !KnownReader(format) {
		return invalid()
	}
	d, e := catalog.Data(s.store.DB, c.id())
	if e != nil || !c.p.permitted(d) {
		return hidden()
	}
	if !s.store.Valid(raw) {
		return storage()
	}
	req := Request{Action: "inspect", Schema: Schema{Format: format}}
	a := s.work(t.Context(), claim, req, s.store.Path(raw), "", func(out Output, _ string) answer {
		if out.Inspection == nil || out.Inspection.Proposal.Format != format {
			return invalid()
		}
		return ok(nil)
	})
	if a.status != 200 {
		if t.Context().Err() != nil || !s.auth.valid(c.p) {
			return hidden()
		}
		if a.status >= 500 || a.status == 429 {
			return a
		}
		t.Reject()
		return fail(422, "FILE_FORMAT", "The declared reader could not inspect this file. Review the source version.")
	}
	c.r = c.r.WithContext(t.Context())
	var result answer
	if !t.Publish(func() bool {
		// attachUpload handles even an ambiguous catalogue commit.
		attached = true
		result = s.attachUpload(c, claim, d, raw, origin, 202, "")
		return result.status == 202
	}) {
		return hidden()
	}
	return result
}
