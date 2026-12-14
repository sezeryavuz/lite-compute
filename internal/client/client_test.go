// SPDX-License-Identifier: Apache-2.0
package client

import (
	"bytes"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestTransport(t *testing.T) {
	token := ID() + ID()
	t.Setenv("LITECOMPUTE_TOKEN", token)
	for _, origin := range []string{"http://example.invalid", "http://localhost:8761", "http://127.0.0.1:0", "https://example.test/path", "https://example.test?token", "https://example.test#", "https://someone@example.test"} {
		t.Setenv("LITECOMPUTE_URL", origin)
		for _, profile := range []string{"local", "hosted", "bad"} {
			if connect(profile, false) != nil {
				t.Fatal("untrusted origin")
			}
		}
	}
	var redirected atomic.Bool
	destination := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) { redirected.Store(true) }))
	defer destination.Close()
	for name, expected := range map[string]string{"mismatch": "INCOMPATIBLE_SERVICE", "echo": "INCOMPATIBLE_SERVICE", "large": "RESPONSE_LIMIT", "redirect": "REDIRECT_DENIED", "deny": "FORBIDDEN"} {
		origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.URL.RequestURI() != "/api/v1/session" || r.Header.Get("Authorization") != "Bearer "+token {
				t.Error("wrong request")
			}
			w.Header().Set("Content-Type", "application/json")
			switch name {
			case "redirect":
				http.Redirect(w, r, destination.URL, 307)
			case "large":
				_, _ = w.Write(bytes.Repeat([]byte("x"), 2*MiB+1))
			case "echo":
				_, _ = w.Write(Canon(Map{"api": "v1", "token": token}))
			case "deny":
				w.WriteHeader(403)
				_, _ = fmt.Fprint(w, `{"error":{"code":"FORBIDDEN","message":"private content"}}`)
			default:
				_, _ = fmt.Fprint(w, `{"api":"v2","owner":false}`)
			}
		}))
		t.Setenv("LITECOMPUTE_URL", origin.URL)
		c := connect("local", false)
		out, code := c.call("discover", Map{})
		if code == 0 || value(object(out["error"]), "code") != expected || bytes.Contains(Canon(out), []byte(token)) || bytes.Contains(Canon(out), []byte("private content")) {
			t.Fatal(name)
		}
		origin.Close()
		if _, e := c.session(); e != unavailable {
			t.Fatal("unavailable endpoint")
		}
	}
	if redirected.Load() {
		t.Fatal("followed redirect")
	}
}
func TestProtocol(t *testing.T) {
	for _, version := range []string{"2025-06-18", protocol, "unsupported"} {
		a := adapter{c: &connection{}}
		invoke := func(method string, params Map) Map {
			return a.message(Canon(Map{"jsonrpc": "2.0", "method": method, "params": params, "id": 23}))
		}
		if invoke("tools/list", Map{})["error"] == nil {
			t.Fatal("early access")
		}
		reply := invoke("initialize", Map{"protocolVersion": version, "capabilities": Map{}, "clientInfo": Map{"name": "test", "version": "1"}})
		if version == "unsupported" {
			version = protocol
		}
		if object(reply["result"])["protocolVersion"] != version {
			t.Fatal("negotiation")
		}
		if a.message([]byte(`{"jsonrpc":"2.0","method":"notifications/initialized"}`)) != nil {
			t.Fatal("notification reply")
		}
		for _, name := range []string{"submit", "execute", "provider", "run_sql", "upload", "cancel"} {
			if invoke("tools/call", Map{"name": name})["error"] == nil {
				t.Fatal("write route")
			}
		}
		for _, args := range []Map{{"limit": 0}, {"limit": 11}, {"url": "https://example.test"}, {"path": "file"}, {"offset": 1.25}, {"query": nil}, {"version": "../x"}} {
			if invoke("tools/call", Map{"name": "methods", "arguments": args})["error"] == nil {
				t.Fatal("invalid option accepted")
			}
		}
		if len(Canon(invoke("tools/list", Map{}))) > maxOutput {
			t.Fatal("unbounded catalogue")
		}
	}
	var out bytes.Buffer
	for _, data := range []string{`{"id":1,"id":2}` + "\n", strings.Repeat("a", maxInput+1) + "\n"} {
		out.Reset()
		serve(&connection{}, strings.NewReader(data), &out)
		if !strings.Contains(out.String(), "-32700") || bytes.Count(out.Bytes(), []byte{'\n'}) != 1 {
			t.Fatal("bad frame")
		}
	}
}
