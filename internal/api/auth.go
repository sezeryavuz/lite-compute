// SPDX-License-Identifier: Apache-2.0
package api

import (
	"crypto/subtle"
	"github.com/sezeryavuz/lite-compute/internal/catalog"
	"net/http"
	"slices"
	"strings"
	"sync"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type Principal struct {
	ID       string   `json:"id"`
	Owner    bool     `json:"owner"`
	Grants   []string `json:"grants"`
	Datasets []string `json:"datasets"`
	Expires  int64    `json:"expires"`
	Recent   int64    `json:"-"`
	CSRF     string   `json:"-"`
}

func (p Principal) has(want string) bool { return p.Owner || slices.Contains(p.Grants, want) }
func (p Principal) sees(id string) bool  { return p.Owner || slices.Contains(p.Datasets, id) }

type Access struct {
	Gateway  string
	mu       sync.Mutex
	sessions map[string]Principal
	pairing  string
	until    int64
	attempts []int64
	hosted   bool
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
	if !ok || p.Expires <= Now() {
		return Principal{}, false
	}
	if browser && r.Method != "GET" && (p.CSRF == "" || r.Header.Get("X-CSRF-Token") != p.CSRF || r.Header.Get("Origin") == "") {
		return Principal{}, false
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
func (s *Service) clients(c *call) answer {
	if !c.p.Owner || Now()-c.p.Recent > 300 {
		return denied()
	}
	if c.r.Method == "DELETE" {
		s.auth.revoke(c.id())
		s.queue.recheck()
		return ok(Map{"revoked": true})
	}
	var p Principal
	if !c.decode(&p) || p.Owner || p.ID != "" || p.Expires <= Now() || p.Expires > Now()+3600 || len(p.Datasets) > 50 {
		return invalid()
	}
	for _, id := range p.Datasets {
		d, e := catalog.Data(s.store.DB, id)
		if e != nil {
			return hidden()
		}
		if p.has("data:read") && !d.Rights.Rows || p.has("run:read") && !d.Rights.Results || p.has("catalog:read") && !d.Rights.Metadata {
			return denied()
		}
	}
	for _, g := range p.Grants {
		if !slices.Contains([]string{"catalog:read", "methods:read", "data:read", "run:create", "run:read", "run:cancel", "export:result", "export:data"}, g) {
			return denied()
		}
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
