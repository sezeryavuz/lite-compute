// SPDX-License-Identifier: Apache-2.0
package api

import (
	"github.com/sezeryavuz/lite-compute/internal/catalog"
	"os"
	"strconv"
	"strings"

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
	s.route("POST /providers/zenodo/previews", "owner", s.remote)
	s.route("POST /providers/zenodo/searches", "owner", s.remote)
	s.route("GET /providers/zenodo/records/{id}", "owner", s.remote)
	s.route("POST /datasets/{id}/fetches", "owner", s.remote)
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
		if !c.match(rev) || !p.Allowance(id, rev, provider.Defaults, true) {
			return stale()
		}
	case strings.HasSuffix(path, "/limits"):
		var l provider.Allowance
		if !c.decode(&l) {
			return invalid()
		}
		if !c.match(rev) || !p.Allowance(id, rev, l, false) {
			return stale()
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
		if c.r.Header.Get("X-Confirmation") == "" {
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
	if strings.HasSuffix(path, "/preview") || strings.HasSuffix(path, "/previews") {
		data, f := p.Preview(c.p.ID, x.Action)
		if f != nil {
			return problem(f)
		}
		return ok(data)
	}
	data, obj, f := p.Do(c.r.Context(), c.p.ID, x.Confirmation, x.Action)
	if f != nil {
		switch f.Code {
		case "METADATA_LIMIT", "SEARCH_LIMIT", "TRANSFER_LIMIT", "PACING", "GLOBAL_RATE", "SEARCH_RATE", "COOLDOWN", "BYTE_LIMIT", "IN_FLIGHT", "UPSTREAM_LIMIT":
			state := p.Status(c.p.ID)
			if next, ok := state["earliestMs"].(Map)[x.Op].(int64); ok && next > 0 {
				seconds := max(1, (next-state["nowMs"].(int64)+999)/1000)
				c.w.Header().Set("Retry-After", strconv.FormatInt(seconds, 10))
			}
			return answer{429, Map{"error": f, "budget": state}}
		case "CONFIRMATION":
			return stale()
		case "RIGHTS", "DISCONNECTED":
			return denied()
		}
		return problem(f)
	}
	if obj != nil {
		d, e := catalog.Data(s.store.DB, c.id())
		if e != nil {
			os.Remove(s.store.Path(*obj))
			return hidden()
		}
		hold, err := s.store.ReserveUpload(65536)
		if err != nil {
			os.Remove(s.store.Path(*obj))
			return problem(err)
		}
		defer hold.Release()
		result := s.newDraft(c, hold, d, *obj, data, 202, "")
		if result.status >= 400 {
			// Remove only a failed draft with no committed reference.
			var refs int
			if s.store.DB.QueryRow("SELECT count(*) FROM parts WHERE object=?", obj.ID).Scan(&refs) == nil && refs == 0 {
				os.Remove(s.store.Path(*obj))
			}
		}
		return result
	}
	data["budget"] = p.Status(c.p.ID)
	return ok(data)
}
