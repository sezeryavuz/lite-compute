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
	secret := p.current.key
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
