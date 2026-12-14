// SPDX-License-Identifier: Apache-2.0
package exact

import (
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestCompare(t *testing.T) {
	q, raw, _ := motion(t)
	q.Action = "compare"
	q.Right = &q.Schema
	raw += strings.Repeat("0,0\n", 93)
	changed := raw + "0,-1\n"
	o := Compare(q, strings.NewReader(raw), strings.NewReader(changed))
	if o.Error != nil || o.Result.Estimates["changed"] != 1 {
		t.Fatal(o.Error)
	}
	edits := o.Result.Estimates["edits"].([]Map)
	if edits[0]["record"] != nil || edits[0]["otherRecord"] != 101 {
		t.Fatal(edits)
	}
	changed = strings.ReplaceAll(raw, "0,0\n", "0.000000,-0.000001\n")
	o = Compare(q, strings.NewReader(raw), strings.NewReader(changed))
	edits = o.Result.Estimates["edits"].([]Map)
	if len(edits) != 64 || edits[0]["after"] != "-0.000001" || o.Result.Estimates["changed"] != 94 || o.Result.Estimates["truncated"] != true {
		t.Fatal(o.Result.Estimates)
	}
	changed = strings.Replace(raw, "4,8", "4.000000,+08", 1)
	o = Compare(q, strings.NewReader(changed), strings.NewReader(raw))
	if o.Result.Estimates["changed"] != 0 {
		t.Fatal("lexical change is not a value change")
	}
	o = Compare(q, strings.NewReader(raw), strings.NewReader(changed+"4,0.0000001\n"))
	if o.Error == nil || o.Error.Code != "INVALID_DECIMAL" {
		t.Fatal("right parser")
	}
}
