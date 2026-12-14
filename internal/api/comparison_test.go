// SPDX-License-Identifier: Apache-2.0
package api

import (
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestComparisonDimensions(t *testing.T) {
	visit := func(method, key, when, group, kind string) Run {
		return Run{Recipe: Map{"method": method, "group": group, "design": Map{"kind": kind, "unitKey": key, "visit": when}}}
	}
	a := visit("paired@1.0.2", "person", "time", "time", "paired")
	b := visit("signed_rank@1.0.1", "person", "time", "time", "paired")
	if k, v := comparisonFields(a, b, true); k != "person" || v != "time" {
		t.Fatal(k, v)
	}
	if k, v := comparisonFields(a, b, false); k != "person" || v != "" {
		t.Fatal(k, v)
	}
	for _, other := range []Run{
		{},
		visit("profile@1.0.1", "person", "time", "time", "paired"),
		visit("paired@1.0.2", "sample", "time", "time", "paired"),
		visit("paired@1.0.2", "person", "phase", "phase", "paired"),
		visit("paired@1.0.2", "person", "time", "phase", "paired"),
		visit("paired@1.0.2", "person", "time", "time", "independent"),
		visit("paired@1.0.2", "person", "", "time", "paired"),
	} {
		if k, v := comparisonFields(a, other, true); k != "" || v != "" {
			t.Fatal("partially matched", k, v)
		}
		if k, v := comparisonFields(other, a, true); k != "" || v != "" {
			t.Fatal("partially matched", k, v)
		}
	}
	for _, bad := range []Run{
		visit("paired@1.0.2", "time", "time", "time", "paired"),
		visit("paired@1.0.2", "person", "", "", "paired"),
		visit("paired@1.0.2", "", "time", "time", "paired"),
	} {
		if k, v := comparisonFields(bad, bad, true); k != "" || v != "" {
			t.Fatal("invalid combination", k, v)
		}
	}
	for _, label := range []string{"ordinal", "non_unique", "unverified", "incompatible"} {
		msg := comparisonBasis(label, true)
		if !strings.Contains(msg, "unit and visit") || !strings.Contains(msg, "positions only") {
			t.Fatal(msg)
		}
	}
}
