// SPDX-License-Identifier: Apache-2.0
package api

import (
	"net/url"
	"strings"
	"testing"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
)

func TestOpaqueIdentifiersNeedTheWholeQuery(t *testing.T) {
	id := "BCDKG" + strings.Repeat("A", 21)
	unit := catalogueFilter{needle: "kg"}
	d := catalog.Dataset{ID: id, Title: "Time"}
	if unit.includes(d) || unit.matchesID(id) {
		t.Fatal("random ID matched a unit search")
	}
	whole := catalogueFilter{needle: strings.ToLower(id)}
	if !whole.includes(d) || !whole.matchesID(id) {
		t.Fatal("complete ID should match")
	}
	d.Title = "Values in kg"
	if !unit.includes(d) {
		t.Fatal("unit in title must still match")
	}
}

func TestExactRecordFilter(t *testing.T) {
	s := &Service{}
	for _, input := range []string{"1", "12980", strings.Repeat("9", 18)} {
		filter, ok := s.searchSpec(url.Values{"recordId": {input}})
		if !ok || filter.record != input {
			t.Fatal("canonical record number rejected", input)
		}
	}
	for _, bad := range [][]string{nil, {""}, {"00019"}, {"-1"}, {"0"}, {"1.1"}, {"19", "19"}, {strings.Repeat("9", 19)}, {"1\n"}, {"１２"}} {
		if _, ok := s.searchSpec(url.Values{"recordId": bad}); ok {
			t.Fatal("invalid record number accepted", bad)
		}
	}
}
