// SPDX-License-Identifier: Apache-2.0
package client

import (
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
)

type roundTripFunc func(*http.Request) (*http.Response, error)

func (f roundTripFunc) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }
func TestBrowserTunnel(t *testing.T) {
	const host = "127.0.0.1:8761"
	origin, _ := url.Parse("https://study.example.test:4433")
	calls := 0
	h := tunnelHandler(origin, host, roundTripFunc(func(r *http.Request) (*http.Response, error) {
		calls++
		if r.Host != origin.Host || r.URL.Host != origin.Host || r.Header.Get("Origin") != origin.String() || r.Header.Get("X-Forwarded-For") != "" || r.Header.Get("If-Match") != "one" || r.Header.Get("X-CSRF-Token") != "two" || r.Header.Get("Authorization") != "" {
			t.Fatal("incorrect forwarding")
		}
		return &http.Response{StatusCode: 202, Header: http.Header{"Etag": {"receipt"}}, Body: io.NopCloser(strings.NewReader("ok"))}, nil
	}))
	for _, pair := range [][2]string{{"other", "http://" + host}, {host, "http://other"}, {host, "null"}, {host, "http://" + host}} {
		r := httptest.NewRequest("POST", "/api/v1/jobs", nil)
		r.Host = pair[0]
		r.Header.Set("Origin", pair[1])
		r.Header.Set("X-Forwarded-For", "ignored")
		r.Header.Set("If-Match", "one")
		r.Header.Set("X-CSRF-Token", "two")
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if pair[0] == host && pair[1] == "http://"+host {
			if w.Code != 202 || w.Header().Get("ETag") != "receipt" {
				t.Fatal(w.Code)
			}
		} else if w.Code != 403 {
			t.Fatal(w.Code)
		}
	}
	if calls != 1 {
		t.Fatal(calls)
	}
	t.Setenv("LITECOMPUTE_MTLS_DIR", t.TempDir())
	t.Setenv("LITECOMPUTE_URL", origin.String())
	t.Setenv("LITECOMPUTE_TOKEN", strings.Repeat("A", 52))
	if connect("hosted", false) != nil {
		t.Fatal("failed pairing fell back to system roots")
	}
}
