// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Storage damage must not turn into extra capacity. Never rely on counting
// only records whose timestamps happen to fall in the current window.
func TestMalformedDebits(t *testing.T) {
	for name, mutate := range map[string]string{
		"empty pause scope":             "INSERT INTO cooldown VALUES ('',1,0)",
		"unknown pause scope":           "INSERT INTO cooldown VALUES ('zenod0',1,0)",
		"missing pause time":            "INSERT INTO cooldown VALUES ('*',0,0)",
		"invalid strikes":               "INSERT INTO cooldown VALUES ('*',1,-1)",
		"unrepresentable strikes":       "INSERT INTO cooldown VALUES ('*',1,9007199254740992)",
		"hidden earlier corruption":     "INSERT INTO cooldown VALUES ('zenodo',-1,0),('*',1,0)",
		"unknown reset window":          "INSERT INTO settings VALUES ('feedback:zenod0',CAST('{}' AS BLOB))",
		"negative bytes":                "UPDATE ledger SET bytes=-1",
		"out of range bytes":            "UPDATE ledger SET bytes=9007199254740992",
		"interrupted with missing time": "UPDATE ledger SET time=0,state='pending'",
		"zero time":                     "UPDATE ledger SET time=0",
		"unrepresentable time":          "UPDATE ledger SET time=9223372036854775807",
		"empty state":                   "UPDATE ledger SET state=''",
		"empty provider":                "UPDATE ledger SET provider=''",
		"empty operation":               "UPDATE ledger SET op=''",
		"metadata with bytes":           "UPDATE ledger SET op='lookup'",
		"incomplete reservation":        "UPDATE ledger SET bytes=0,state='pending'",
		"damaged dispatch":              "INSERT INTO settings SELECT 'dispatch:'||id,CAST('007' AS BLOB) FROM ledger",
		"orphan dispatch":               "INSERT INTO settings SELECT 'dispatch:'||id||'orphan',CAST(time AS BLOB) FROM ledger",
		"unexpected dispatch":           "INSERT INTO settings SELECT 'dispatch:'||id,CAST(time AS BLOB) FROM ledger; UPDATE ledger SET bytes=0",
	} {
		t.Run(name, func(t *testing.T) {
			p, now := setup(t)
			if _, err := p.st.DB.Exec("INSERT INTO ledger VALUES(?, 'zenodo','file','',?,7,'TRANSFER')", ID(), now.UnixMilli()-3000); err != nil {
				t.Fatal(err)
			}
			if _, err := p.st.DB.Exec(mutate); err != nil {
				t.Fatal(err)
			}
			folder := t.TempDir()
			file := filepath.Join(folder, "controls")
			if _, err := p.st.ExportControls(file); err == nil {
				t.Error("invalid debit exported")
			}
			if _, err := os.Stat(file); !os.IsNotExist(err) {
				t.Error("left controls behind")
			}
			if p.Status("owner")["reason"] != "LEDGER" {
				t.Error("missing accounting warning")
			}
			if f := p.reserve(event{ID: ID(), Op: "lookup", Provider: "zenodo"}, Defaults, now.UnixMilli()); f == nil || f.Code != "LEDGER" {
				t.Error("allowed damaged debit or returned an unrelated refusal", f)
			}
			if err := p.st.Verify(); err != nil {
				t.Fatal("local catalogue unavailable", err)
			}
			hold, err := p.st.ReserveUpload(1)
			if err != nil {
				t.Fatal("unrelated local admission blocked", err)
			}
			hold.Release()
			p.Close()
			reopened, err := New(p.st, false, true)
			if err != nil {
				t.Fatal(err)
			}
			defer reopened.Close()
			if reopened.Status("owner")["reason"] != "LEDGER" {
				t.Error("restart concealed damaged ledger")
			}
		})
	}
}

func TestUnknownUsageStillAllowsCredentialRemoval(t *testing.T) {
	p, now := setup(t)
	result, f := p.Connect("owner", now.Unix()+600, "", []byte(ID()+ID()))
	if f != nil {
		t.Fatal(f)
	}
	handle := result["handle"].(string)
	secret := p.current.sealed
	if _, err := p.st.DB.Exec("INSERT INTO ledger VALUES(?, 'zenodo','file','',?,-1,'TRANSFER')", ID(), now.UnixMilli()); err != nil {
		t.Fatal(err)
	}
	status := p.Status("owner")
	if status["reason"] != "LEDGER" || status["usageKnown"] != false || status["allowed"] != false || status["handle"] != handle {
		t.Fatal("unusable recovery state")
	}
	for _, key := range []string{"earliestMs", "capacity", "usage", "localRemaining"} {
		if len(status[key].(Map)) != 0 {
			t.Errorf("inferred %s from unreliable counters", key)
		}
	}
	for op, reason := range status["blocked"].(Map) {
		if reason != "LEDGER" {
			t.Errorf("wrong refusal for %s", op)
		}
	}
	if _, f := p.Connect("owner", now.Unix()+600, handle, []byte(ID()+ID())); f == nil || f.Code != "LEDGER" {
		t.Fatal("replacement allowed with unknown usage", f)
	}
	if !p.Remove("owner", handle) {
		t.Fatal("cannot delete credential with unknown usage")
	}
	for _, b := range secret {
		if b != 0 {
			t.Fatal("retained credential bytes")
		}
	}
	if _, f := p.Connect("owner", now.Unix()+600, "", nil); f == nil || f.Code != "LEDGER" {
		t.Fatal("reconnected with unknown usage", f)
	}
}

func TestSaturatedPauseCounter(t *testing.T) {
	p, now := setup(t)
	if _, err := p.st.DB.Exec("INSERT INTO cooldown VALUES('*',?,?)", now.UnixMilli()-1, MaxJSONInteger); err != nil {
		t.Fatal(err)
	}
	ev := event{ID: ID(), Provider: "zenodo", Op: "lookup"}
	if problem := p.reserve(ev, Defaults, now.UnixMilli()); problem != nil {
		t.Fatal(problem)
	}
	if err := p.finish(ev, 0, "COOLDOWN", nil, 429); err != nil {
		t.Fatal(err)
	}
	var strikes, until int64
	if err := p.st.DB.QueryRow("SELECT strikes,until_ms FROM cooldown WHERE bucket='*'").Scan(&strikes, &until); err != nil {
		t.Fatal(err)
	}
	if strikes != MaxJSONInteger || until < now.UnixMilli()+(60000<<10) {
		t.Fatal("backoff weakened or counter wrapped")
	}
	if _, err := p.st.ExportControls(filepath.Join(t.TempDir(), "controls")); err != nil {
		t.Fatal(err)
	}
	if _, err := p.st.DB.Exec("UPDATE cooldown SET until_ms=9223372036854775807"); err != nil {
		t.Fatal(err)
	}
	if u, err := count(p.st.DB, "zenodo", "", now.UnixMilli()); err != nil || u.Cooldown != LastProviderTime {
		t.Fatal("failed to retain a historical restriction", err)
	}
}
