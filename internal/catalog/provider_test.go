// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestConservativeControlReconciliation(t *testing.T) {
	s := openTest(t)
	at := time.Now().Add(-25 * time.Hour).UnixMilli()
	x := debit{ID: ID(), Provider: "zenodo", Op: "file", Time: at, Bytes: 40, State: "complete"}
	_, err := s.DB.Exec("INSERT INTO ledger VALUES(?,?,?,?,?,?,?)", x.ID, x.Provider, x.Op, x.Search, x.Time, x.Bytes, x.State)
	require(t, err)
	pending := debit{ID: ID(), Provider: "zenodo", Op: "file", Time: at, Bytes: 50, State: "pending"}
	for _, k := range []string{"larger", "later", "negative", "different status", "invalid time", "other operation"} {
		y := x
		switch k {
		case "larger":
			y.Bytes++
		case "later":
			y.Time++
		case "negative":
			y.ID = ID()
			y.Bytes = -1
		case "different status":
			y.State = "uncertain"
		case "invalid time":
			y.ID = ID()
			y.Time = 0
		case "other operation":
			y.Bytes = 0
			y.Op = "lookup"
		}
		if err := s.reconcile(Controls{Ledger: []debit{pending, y}}); err == nil {
			t.Fatal("accepted conflicting control", k)
		}
		var n int
		require(t, s.DB.QueryRow("SELECT count(*) FROM ledger").Scan(&n))
		if n != 1 {
			t.Fatal("left a partial recovery", k)
		}
	}
	before := time.Now().UnixMilli()
	require(t, s.reconcile(Controls{Ledger: []debit{x, pending}}))
	var until, started, amount int64
	var status string
	require(t, s.DB.QueryRow("SELECT until_ms FROM cooldown WHERE bucket='*'").Scan(&until))
	require(t, s.DB.QueryRow("SELECT time,bytes,state FROM ledger WHERE id=?", pending.ID).Scan(&started, &amount, &status))
	if until < before+86400000 || started < before || started+86400000 > until || amount != 50 || status != "uncertain" {
		t.Fatal("missing full restore window", until-before, started-before, amount, status)
	}
}

func TestControlsValidatePausesBeforeMerging(t *testing.T) {
	s := openTest(t)
	good := cooldown{Bucket: "zenodo", Until: time.Now().Add(72 * time.Hour).UnixMilli(), Strikes: 3}
	require(t, s.reconcile(Controls{Pauses: []cooldown{good}}))
	for _, bad := range []cooldown{
		{"", good.Until, 1}, {"zenod0", good.Until, 1}, {"zenodo", 0, 1},
		{"zenodo", -1, 1}, {"*", good.Until, -1}, {"*", good.Until, MaxJSONInteger + 1},
	} {
		prior := good
		prior.Until++
		if s.reconcile(Controls{Pauses: []cooldown{prior, bad}}) == nil {
			t.Error("accepted invalid pause", bad)
		}
		var until int64
		require(t, s.DB.QueryRow("SELECT until_ms FROM cooldown WHERE bucket='zenodo'").Scan(&until))
		if until != good.Until {
			t.Error("committed partial change")
		}
	}
}
