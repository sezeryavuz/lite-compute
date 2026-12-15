// SPDX-License-Identifier: Apache-2.0
package api

import (
	"crypto/subtle"
	"net/http"
	"slices"
	"strings"
	"sync"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type Principal struct {
	Budget        *ClientBudget `json:"budget,omitzero"`
	Usage         *ClientUsage  `json:"usage,omitzero"`
	ID            string        `json:"id"`
	Owner         bool          `json:"owner"`
	Grants        []string      `json:"grants"`
	Datasets      []string      `json:"datasets"`
	Expires       int64         `json:"expires"`
	Recent        int64         `json:"-"`
	CSRF          string        `json:"-"`
	ProviderEpoch string        `json:"-"`
}

func (p Principal) has(want string) bool { return p.Owner || slices.Contains(p.Grants, want) }
func (p Principal) sees(id string) bool  { return p.Owner || slices.Contains(p.Datasets, id) }

type Access struct {
	Gateway   string
	MutualTLS bool
	mu        sync.Mutex
	sessions  map[string]Principal
	pairing   string
	until     int64
	attempts  []int64
	hosted    bool
}

func NewAccess(verifier string) (*Access, string) {
	code := ID()
	a := &Access{sessions: map[string]Principal{}, pairing: Sum([]byte(code)), until: Now() + 300}
	if verifier != "" {
		a.hosted = true
		a.pairing = verifier
		a.until = 1 << 62
		code = ""
	}
	return a, code
}
func (a *Access) exchange(code string) (Principal, string, bool) {
	a.mu.Lock()
	defer a.mu.Unlock()
	now := Now()
	a.attempts = slices.DeleteFunc(a.attempts, func(t int64) bool { return now-t >= 60 })
	if len(a.attempts) >= 8 || now >= a.until {
		return Principal{}, "", false
	}
	a.attempts = append(a.attempts, now)
	if subtle.ConstantTimeCompare([]byte(a.pairing), []byte(Sum([]byte(code)))) != 1 {
		return Principal{}, "", false
	}
	if !a.hosted {
		a.until = 0
		a.pairing = ""
	}
	p := Principal{ID: ID(), Owner: true, Expires: now + 3600, Recent: now, CSRF: ID()}
	token := ID() + ID()
	a.sessions[Sum([]byte(token))] = p
	return p, token, true
}
func (a *Access) authorize(r *http.Request) (Principal, bool) {
	var token string
	browser := false
	if bearer := r.Header.Get("Authorization"); strings.HasPrefix(bearer, "Bearer ") {
		token = strings.TrimPrefix(bearer, "Bearer ")
	} else if c, e := r.Cookie("lc_session"); e == nil {
		token = c.Value
		browser = true
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, ok := a.sessions[Sum([]byte(token))]
	if !ok || p.Expires <= Now() || browser != p.Owner {
		return Principal{}, false
	}
	if browser && (r.Method != "GET" || r.Header.Get("X-Confirmation") != "") {
		if p.CSRF == "" || len(r.Header.Values("X-CSRF-Token")) != 1 || r.Header.Get("X-CSRF-Token") != p.CSRF {
			return Principal{}, false
		}
		// Same-origin browser GETs normally omit Origin. Only a confirmed
		// record GET can use browser-protected Fetch Metadata instead.
		// The outer handler checks Host and every supplied Origin.
		if r.Header.Get("Origin") == "" && (r.Method != "GET" || !strings.HasPrefix(r.URL.Path, "/api/v1/providers/zenodo/records/") ||
			len(r.Header.Values("Sec-Fetch-Site")) != 1 || r.Header.Get("Sec-Fetch-Site") != "same-origin" || r.Header.Get("Sec-Fetch-Mode") != "cors") {
			return Principal{}, false
		}
	}
	return p, true
}
func (a *Access) revoke(id string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	for k, p := range a.sessions {
		if p.ID == id {
			delete(a.sessions, k)
		}
	}
}
func (a *Access) issue(p Principal) string {
	a.mu.Lock()
	defer a.mu.Unlock()
	token := ID() + ID()
	a.sessions[Sum([]byte(token))] = p
	return token
}

// extend only covers a dataset just created by this grant. Scope added to
// a bearer is copied so a concurrent request sees an immutable list.
func (a *Access) extend(p Principal, id string) bool {
	if p.Owner {
		return a.valid(p)
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	for key, current := range a.sessions {
		if current.ID == p.ID && current.Expires > Now() && current.has("dataset:create") && len(current.Datasets) < 50 {
			current.Datasets = append(slices.Clone(current.Datasets), id)
			a.sessions[key] = current
			return true
		}
	}
	return false
}

// A late quota or commit failure must not consume the grant's dataset limit.
func (a *Access) undoExtend(p Principal, id string) {
	if p.Owner {
		return
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	for key, current := range a.sessions {
		if current.ID == p.ID {
			if i := slices.Index(current.Datasets, id); i >= 0 {
				current.Datasets = slices.Delete(slices.Clone(current.Datasets), i, i+1)
				a.sessions[key] = current
			}
		}
	}
}

func (a *Access) roster(remove string) []Principal {
	a.mu.Lock()
	defer a.mu.Unlock()
	out := []Principal{}
	for key, p := range a.sessions {
		if p.Expires <= Now() || (!p.Owner && remove != "" && p.ID == remove) {
			delete(a.sessions, key)
		} else if !p.Owner {
			out = append(out, p)
		}
	}
	slices.SortFunc(out, func(a, b Principal) int { return strings.Compare(a.ID, b.ID) })
	return out
}

func (p Principal) permitted(d catalog.Dataset) bool {
	return p.Owner || (!p.has("data:read") || d.Rights.Rows) && (!p.has("run:read") || d.Rights.Results) && (!p.has("catalog:read") || d.Rights.Metadata)
}
func (s *Service) clients(c *call) answer {
	if c.r.Method == "GET" {
		offset, limit, valid := c.page()
		if !valid {
			return invalid()
		}
		list := s.auth.roster("")
		offset = min(len(list), offset)
		return ok(Map{"items": list[offset:min(len(list), offset+limit)]})
	}
	if !c.p.Owner || c.r.Method == "POST" && Now()-c.p.Recent > 300 {
		return denied()
	}
	if c.r.Method == "DELETE" {
		s.auth.roster(c.id())
		s.queue.recheck()
		return ok(Map{"revoked": true})
	}
	var p Principal
	if !c.decode(&p) || !p.bounds(c.body) || p.Owner || p.ID != "" || p.Expires <= Now() || p.Expires > Now()+3600 || len(p.Datasets) > 50 || len(p.Grants) == 0 || len(p.Grants) > 12 {
		return invalid()
	}
	if p.has("data:write") && !p.has("data:read") || p.has("dataset:create") && !p.has("data:write") || p.has("run:cancel") && !p.has("run:read") {
		return denied()
	}
	for _, id := range p.Datasets {
		d, e := catalog.Data(s.store.DB, id)
		if e != nil {
			return hidden()
		}
		if !p.permitted(d) {
			return denied()
		}
	}
	for _, g := range p.Grants {
		if !slices.Contains([]string{"catalog:read", "methods:read", "data:read", "data:write", "dataset:create", "run:create", "run:read", "run:cancel", "export:result", "export:data", "provider:discover", "provider:fetch"}, g) {
			return denied()
		}
	}
	if p.has("provider:fetch") && (!p.has("provider:discover") || !p.has("data:write") || len(p.Datasets) == 0 && !p.has("dataset:create")) {
		return denied()
	}
	if p.has("provider:discover") {
		p.ProviderEpoch = s.providers.Delegation(c.p.ID)
		if p.ProviderEpoch == "" {
			return denied()
		}
		p.Expires = min(p.Expires, c.p.Expires)
	}
	if p.Budget != nil {
		p.Usage = &ClientUsage{}
	}
	p.ID = ID()
	return created(Map{"client": p, "token": s.auth.issue(p)})
}
func (s *Service) login(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" || r.Header.Get("Origin") != s.origin || !strings.HasPrefix(r.Header.Get("Content-Type"), "application/json") {
		w.WriteHeader(403)
		return
	}
	var x struct {
		Code string `json:"code"`
	}
	if b, e := limited(r.Body, 1024); e != nil || Decode(b, &x) != nil {
		w.WriteHeader(400)
		return
	}
	p, t, ok := s.auth.exchange(x.Code)
	if !ok {
		w.WriteHeader(401)
		return
	}
	http.SetCookie(w, &http.Cookie{Name: "lc_session", Value: t, Path: "/", Secure: s.auth.hosted, HttpOnly: true, SameSite: http.SameSiteStrictMode, Expires: time.Unix(p.Expires, 0)})
	send(w, answer{200, Map{"csrf": p.CSRF, "expires": p.Expires}})
}
