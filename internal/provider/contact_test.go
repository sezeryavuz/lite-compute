// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"context"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestOnePageContact(t *testing.T) {
	p, now := setup(t)
	contact := ID() + "@example.invalid"
	action := Action{Op: "search", Term: "synthetic", Page: 1, Size: 1}
	apply := func(s string, consent bool) Action {
		a := action
		a.Contact = s
		a.Identify = consent
		return a
	}
	for _, a := range []Action{apply(contact, false), apply("", true), apply("Header\r\nx: test", true), apply("x@local", true),
		apply("(test)"+contact, true), apply("A..B@example.invalid", true), apply(strings.Repeat("x", 65)+"@example.invalid", true),
		{Op: "lookup", Record: "1", Contact: contact, Identify: true},
		{Op: "test", Contact: contact, Identify: true}} {
		if _, f := p.Preview("owner", a); f == nil {
			t.Fatal("unsuitable contact accepted")
		}
	}
	yes := apply(contact, true)
	if _, f := p.Review("client", p.Delegation("owner"), yes); f == nil {
		t.Fatal("client supplied contact")
	}
	review, f := p.Preview("owner", yes)
	if f != nil || bytes.Contains(Canon(review), []byte(contact)) {
		t.Fatal("contact in response")
	}
	if _, _, f = p.Do(context.Background(), "owner", review["confirmation"].(string), action); f == nil {
		t.Fatal("contact changed after review")
	}
	sent := 0
	p.wire = wireFunc(func(r *http.Request) (*http.Response, error) {
		sent++
		if strings.Contains(r.URL.String(), strings.Split(contact, "@")[0]) || strings.Contains(r.UserAgent(), contact) != (sent == 1) {
			t.Fatal("unexpected contact disclosure")
		}
		return (fixture{}).RoundTrip(r)
	})
	for i, a := range []Action{yes, action} {
		if i == 1 {
			*now = now.Add(3 * time.Second)
		}
		review, f := p.Preview("owner", a)
		if f != nil {
			t.Fatal(f)
		}
		result, _, f := p.Do(context.Background(), "owner", review["confirmation"].(string), a)
		if f != nil || bytes.Contains(Canon(result), []byte(contact)) {
			t.Fatal("contact transfer or result")
		}
	}
	if sent != 2 || bytes.Contains(Canon(p.Status("owner")), []byte(contact)) {
		t.Fatal("contact retained")
	}
	for _, name := range []string{"catalog.sqlite", "catalog.sqlite-wal"} {
		b, e := os.ReadFile(filepath.Join(p.st.Root, name))
		if e != nil && !os.IsNotExist(e) || bytes.Contains(b, []byte(contact)) {
			t.Fatal("catalogue disclosure")
		}
	}
}
