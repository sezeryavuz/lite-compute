// SPDX-License-Identifier: Apache-2.0
package api

import (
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
