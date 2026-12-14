// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"testing"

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
