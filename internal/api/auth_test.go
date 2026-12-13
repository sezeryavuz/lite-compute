// SPDX-License-Identifier: Apache-2.0
package api

import (
	"net/http"
	"net/http/httptest"
	"sync"
	"sync/atomic"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestScopesAndSessionTypes(t *testing.T) {
	a, code := NewAccess("")
	owner, token, ok := a.exchange(code)
	if !ok {
		t.Fatal("pair")
	}
	if _, _, ok = a.exchange(code); ok {
		t.Fatal("code reused")
	}
	r := httptest.NewRequest(http.MethodGet, "http://localhost/api/v1/session", nil)
	r.Header.Set("Authorization", "Bearer "+token)
	if _, ok = a.authorize(r); ok {
		t.Fatal("session used as bearer")
	}
	r.Header.Del("Authorization")
	r.AddCookie(&http.Cookie{Name: "lc_session", Value: token})
	if _, ok = a.authorize(r); !ok {
		t.Fatal("cookie")
	}
	r.Header.Set("X-Confirmation", ID())
	if _, ok = a.authorize(r); ok {
		t.Fatal("confirmed network request without CSRF")
	}
	r.Header.Set("Origin", "http://localhost")
	r.Header.Set("X-CSRF-Token", owner.CSRF)
	if _, ok = a.authorize(r); !ok {
		t.Fatal("confirmed owner")
	}
	a.roster(owner.ID)
	if !a.valid(owner) {
		t.Fatal("client revocation affected owner")
	}
	a.revoke(owner.ID)
	if a.valid(owner) {
		t.Fatal("revoked cookie")
	}
}

func TestConcurrentScopeExtension(t *testing.T) {
	a, _ := NewAccess("")
	p := Principal{ID: ID(), Grants: []string{"dataset:create", "data:read", "data:write"}, Expires: Now() + 10}
	token := a.issue(p)
	r := httptest.NewRequest(http.MethodGet, "http://localhost/api/v1/datasets", nil)
	r.Header.Set("Authorization", "Bearer "+token)
	var count atomic.Int64
	var wg sync.WaitGroup
	for range 80 {
		wg.Go(func() {
			if a.extend(p, ID()) {
				count.Add(1)
			}
			if current, ok := a.authorize(r); !ok || len(current.Datasets) > 50 {
				t.Error("bound")
			}
			_ = a.roster("")
		})
	}
	wg.Wait()
	if count.Load() != 50 || len(a.roster("")[0].Datasets) != 50 {
		t.Fatal("invalid number of datasets")
	}
	previous := a.roster("")[0]
	removed := previous.Datasets[0]
	a.undoExtend(p, removed)
	a.undoExtend(p, removed)
	if len(previous.Datasets) != 50 || !previous.sees(removed) || a.roster("")[0].sees(removed) || len(a.roster("")[0].Datasets) != 49 || !a.extend(p, ID()) {
		t.Fatal("rollback of a late quota failure")
	}
	if len(a.roster(p.ID)) != 0 || a.extend(p, ID()) {
		t.Fatal("revoked bearer")
	}
}
