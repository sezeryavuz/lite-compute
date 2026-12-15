// SPDX-License-Identifier: Apache-2.0
package main

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

func TestInitializeExactlyOnce(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "initialize")
	check := func(init, refused bool) {
		t.Helper()
		v, e := firstStart(root, "library")
		if v != init || (e != nil) != refused {
			t.Fatal("incorrect initialization decision")
		}
	}
	check(false, false)
	if os.WriteFile(path, []byte("changed"), 0400) != nil {
		t.Fatal("fixture")
	}
	check(false, true)
	if os.Remove(path) != nil || os.WriteFile(path, []byte("library"), 0400) != nil {
		t.Fatal("fixture")
	}
	other := filepath.Join(root, "catalog.sqlite")
	if os.WriteFile(other, nil, 0600) != nil {
		t.Fatal("fixture")
	}
	check(false, true)
	if os.Remove(other) != nil {
		t.Fatal("fixture")
	}
	check(true, false)
	check(false, false)
	if os.Symlink("outside", path) != nil {
		t.Fatal("fixture")
	}
	check(false, true)
}
func TestHealthPortIsNotAnApplicationRoute(t *testing.T) {
	h := readiness(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(200) }))
	for _, p := range []string{"/", "/api/v1/session", "/healthz", "/%72eadyz", "/readyz?a=b", "/readyz"} {
		for _, m := range []string{"GET", "POST"} {
			w := httptest.NewRecorder()
			h.ServeHTTP(w, httptest.NewRequest(m, p, nil))
			if (w.Code == 200) != (p == "/readyz" && m == "GET") {
				t.Fatal(p, m, w.Code)
			}
		}
	}
}
