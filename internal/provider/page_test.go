// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"context"
	"io"
	"net/http"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestSearchPageShape(t *testing.T) {
	action := Action{Op: "search", Search: ID(), Page: 1, Size: 10}
	refuse := func(name string, body []byte) {
		t.Helper()
		if page, f := project(body, action); page != nil || f == nil || f.Code != "METADATA" {
			t.Errorf("accepted ambiguous page: %s", name)
		}
	}
	for _, body := range []string{"null", "{}", "[]", `{"hits":null}`, `{"hits":{}}`, `{"hits":{"hits":null}}`, `{"hits":{"hits":{}}}`, `{"hits":{"hits":[],"hits":[]}}`, `{"hits":{"hits":[null]}}`} {
		refuse(body, []byte(body))
	}
	record, _, _ := openExample()
	for _, kind := range []string{"identical", "hidden", "revised", "unidentified", "too long"} {
		other, _, _ := openExample()
		switch kind {
		case "hidden":
			other["hidden"] = true
		case "revised":
			other["doi"] = "10.0000/example.2"
		case "unidentified":
			delete(other, "id")
		case "too long":
			other["id"] = 2
			action.Size = 1
		}
		refuse(kind, Canon(Map{"hits": Map{"hits": []Map{record, other}}}))
	}
}

func TestSearchPageBoundary(t *testing.T) {
	action := Action{Op: "search", Search: ID(), Page: 99, Size: 10}
	closed, _, _ := openExample()
	closed["hidden"] = true
	record, _, _ := openExample()
	record["id"] = 2
	for step, records := range [][]Map{{}, {closed}, {closed, record}} {
		for _, number := range []int{99, 100} {
			action.Page = number
			page, f := project(Canon(Map{"hits": Map{"hits": records}, "links": Map{"next": "https://ignored.invalid"}}), action)
			if f != nil {
				t.Fatal(f)
			}
			rows, ok := page["results"].([]Record)
			if !ok || rows == nil || len(rows) != max(0, step-1) || len(rows) == 1 && rows[0].ID != "2" {
				t.Fatal("unexpected public projection")
			}
			next, more := page["nextPage"]
			if page["page"] != number || page["searchId"] != action.Search || bytes.Contains(Canon(page), []byte("ignored.invalid")) ||
				more != (number == 99) || more && next != 100 {
				t.Fatal("page navigation")
			}
		}
	}
}

func TestAmbiguousPageCostsOneAttemptWithoutGrantingReview(t *testing.T) {
	p, now := setup(t)
	calls := 0
	p.wire = wireFunc(func(req *http.Request) (*http.Response, error) {
		calls++
		if calls == 1 {
			return (fixture{}).RoundTrip(req)
		}
		if calls != 2 || req.URL.Query().Get("page") != "2" {
			t.Fatal("unexpected follow-up")
		}
		record, _, _ := openExample()
		record["id"] = 2
		body := Canon(Map{"hits": Map{"hits": []Map{record, record}}})
		return &http.Response{StatusCode: 200, ContentLength: int64(len(body)), Body: io.NopCloser(bytes.NewReader(body)), Header: http.Header{"Content-Type": {"application/json"}}}, nil
	})
	a := Action{Op: "search", Term: "sample", Page: 1, Size: 10}
	request := func() (Map, *Fault) {
		view, f := p.Preview("owner", a)
		if f != nil {
			t.Fatal(f)
		}
		page, _, f := p.Do(context.Background(), "owner", view["confirmation"].(string), a)
		return page, f
	}
	first, f := request()
	if f != nil || first["nextPage"] != 2 {
		t.Fatal("first page", f)
	}
	a.Search = first["searchId"].(string)
	a.Page = 2
	*now = now.Add(3 * time.Second)
	if out, f := request(); f == nil || f.Code != "METADATA" || out != nil {
		t.Fatal("ambiguous page")
	}
	if _, ok := p.records[recordKey{"owner", "2"}]; ok || p.searches[a.Search].next != 2 {
		t.Fatal("review changed")
	}
	retry, f := p.Preview("owner", a)
	if f != nil || retry["searchRemaining"] != 2 {
		t.Fatal("review retry", f)
	}
	u := p.Status("owner")["usage"].(usage)
	if calls != 2 || u.Metadata != 2 || u.Pending != 0 || u.Files != 0 || u.Bytes != 0 {
		t.Fatal("wrong accounting")
	}
}
