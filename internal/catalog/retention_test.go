// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"bytes"
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func openTest(t *testing.T) *Store {
	t.Helper()
	s, e := Open(filepath.Join(t.TempDir(), "private"), "small", true)
	if e != nil {
		t.Fatal(e)
	}
	t.Cleanup(s.Close)
	return s
}
func require(t *testing.T, e error) {
	t.Helper()
	if e != nil {
		t.Fatal(e)
	}
}
func sized(t *testing.T, path string, n, when int64) {
	t.Helper()
	f, e := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_EXCL, 0600)
	require(t, e)
	require(t, f.Truncate(n))
	require(t, f.Close())
	ts := time.Unix(when, 0)
	require(t, os.Chtimes(path, ts, ts))
}
func saveFixture(t *testing.T, s *Store, body string) (string, string, Object) {
	t.Helper()
	o, e := s.Save(bytes.NewBufferString(body), MiB)
	require(t, e)
	d, v := ID(), ID()
	require(t, s.Tx(func(tx *sql.Tx) error {
		if _, e := tx.Exec("INSERT INTO datasets VALUES(?,?,?,0,0)", d, Canon(Dataset{ID: d, Title: "Synthetic"}), Now()); e != nil {
			return e
		}
		if e := Put(tx, v, "version", d, Version{ID: v, Dataset: d, Raw: o, Table: Table{Rows: 1, Typed: Sum([]byte(body)), Schema: Schema{Format: "csv@1.0.0"}}}, 0); e != nil {
			return e
		}
		return Attach(tx, v, "raw", o)
	}))
	return d, v, o
}

func TestExpiryAndProtection(t *testing.T) {
	s := openTest(t)
	now := Now()
	d, v, original := saveFixture(t, s, "permanent")
	old, e := s.Save(bytes.NewBufferString("temporary"), MiB)
	require(t, e)
	require(t, s.Tx(func(tx *sql.Tx) error {
		_, e := tx.Exec("INSERT INTO ledger VALUES('event','simulation','read','',?,0,'complete')", now*1000)
		if e != nil {
			return e
		}
		if _, e = tx.Exec("INSERT INTO operations VALUES('key','intent',200,'',?)", now+6*86400); e != nil {
			return e
		}
		if e = Put(tx, "draft", "draft", d, Map{}, now); e != nil {
			return e
		}
		if e = Attach(tx, "draft", "raw", old); e != nil {
			return e
		}
		if e = Attach(tx, "draft", "material", original); e != nil {
			return e
		}
		return Put(tx, "link", "export", d, Map{}, now, v)
	}))
	for _, x := range []struct {
		path   string
		n, age int64
	}{
		{"cache/lc-fresh", 16 * MiB, 1}, {"cache/lc-over", 1, 2}, {"cache/lc-too-old", 1, 6 * 3600},
		{"diagnostics/lc-current", 10 * MiB, 1}, {"diagnostics/lc-over", 1, 2}, {"diagnostics/lc-expired", 1, 72 * 3600},
		{"diagnostics/unrecognized", 1, 80 * 3600},
	} {
		sized(t, filepath.Join(s.Root, x.path), x.n, now-x.age)
	}
	before := s.Space()
	p, e := s.cleanupAt(true, "", false, now)
	require(t, e)
	if p.Classes["diagnostics"].Bytes != 2 || p.Classes["cache"].Bytes != 2 || p.Classes["unreferenced"].Bytes != old.Bytes || p.Classes["draft"].Count != 1 || p.Classes["export"].Count != 1 || !s.Valid(old) {
		t.Fatalf("bad preview %+v", p)
	}
	if _, e = s.cleanupAt(false, p.Revision, false, now+6*3600+1); !errors.Is(e, ErrConflict) {
		t.Fatal(e)
	}
	applied, e := s.cleanupAt(false, p.Revision, false, now)
	require(t, e)
	if applied.Revision != p.Revision || s.Valid(old) || !s.Valid(original) {
		t.Fatal("bad cleanup")
	}
	after := s.Space()
	if after.Cache != 16*MiB || after.Diagnostics != 10*MiB+1 || after.Saved < before.Saved || after.Drafts != 0 {
		t.Fatalf("accounting %+v %+v", before, after)
	}
	_, e = s.cleanupAt(false, "", true, now)
	require(t, e)
	if x := s.Space(); x.Cache != 0 || x.Diagnostics != after.Diagnostics || x.Raw != original.Bytes || !s.Valid(original) {
		t.Fatal("pressure purge")
	}
	var n int
	require(t, s.DB.QueryRow("SELECT (SELECT count(*) FROM operations)+(SELECT count(*) FROM ledger)").Scan(&n))
	if n != 2 {
		t.Fatal("protected controls lost")
	}
	require(t, s.Verify())
}

func TestLimitsAndReserve(t *testing.T) {
	s := openTest(t)
	_, _, o := saveFixture(t, s, "retained")
	for _, x := range []struct {
		ratio   int64
		warning string
	}{{7999, ""}, {8000, "STORAGE_HIGH"}, {8001, "STORAGE_HIGH"}, {9499, "STORAGE_HIGH"}, {9500, "CLEAN_DISPOSABLE"}, {9501, "CLEAN_DISPOSABLE"}, {9999, "CLEAN_DISPOSABLE"}, {10000, "CAPACITY"}, {10001, "CAPACITY"}} {
		s.Limits.Saved = s.Space().Saved * 10000 / x.ratio
		if got := s.Space().Warning; got != x.warning {
			t.Fatalf("%d %s", x.ratio, got)
		}
	}
	if _, e := s.Reserve(1, 0); e == nil {
		t.Fatal("overrun")
	}
	s.Limits.Saved = s.Space().Saved + MiB
	s.Limits.Saved += controlFloor(s.Limits.Saved)
	if s.Space().Available != MiB {
		t.Fatal("control margin is not separate")
	}
	available := s.Space().Admission
	if _, e := s.Reserve(0, available); e == nil {
		t.Fatal("journal not protected")
	}
	if _, e := s.Reserve(0, 1<<62); e == nil {
		t.Fatal("overflow")
	}
	var wg sync.WaitGroup
	results := make(chan func(), 20)
	for range 20 {
		wg.Go(func() {
			if release, e := s.Reserve(MiB, 0); e == nil {
				results <- release
			}
		})
	}
	wg.Wait()
	close(results)
	if len(results) != 1 {
		t.Fatalf("%d reserved", len(results))
	}
	for f := range results {
		f()
		f()
	}
	if s.Space().Reserved != 0 || !s.Valid(o) {
		t.Fatal("reservation leak")
	}
}

func TestCascadeAndQuarantine(t *testing.T) {
	s := openTest(t)
	d1, v1, o1 := saveFixture(t, s, "first")
	d2, v2, o2 := saveFixture(t, s, "second")
	p, e := s.Removal(d1, true, "")
	require(t, e)
	require(t, s.Tx(func(tx *sql.Tx) error {
		if e := Put(tx, "derived", "version", d2, Map{}, 0, v2, v1); e != nil {
			return e
		}
		return Attach(tx, "derived", "raw", o2)
	}))
	if _, e = s.Removal(d1, false, p.Revision); !errors.Is(e, ErrConflict) {
		t.Fatal("stale deletion")
	}
	p, e = s.Removal(d1, true, "")
	require(t, e)
	if p.Records["version"] != 2 || p.Objects.Count != 1 || len(p.AlsoAffects) != 1 || p.AlsoAffects[0] != d2 {
		t.Fatal(p)
	}
	_, e = s.Removal(d1, false, p.Revision)
	require(t, e)
	if s.Valid(o1) || !s.Valid(o2) || !s.Healthy() {
		t.Fatal("wrong graph")
	}
	require(t, s.Verify())
	require(t, os.WriteFile(s.Path(o2), []byte("broken"), 0600))
	if s.Valid(o2) || s.Healthy() {
		t.Fatal("corruption accepted")
	}
	if _, e = s.Reserve(1, 0); e == nil {
		t.Fatal("write in quarantine")
	}
}
func TestNoImplicitUpgrade(t *testing.T) {
	s := openTest(t)
	if _, e := Open(s.Root, "", false); e == nil {
		t.Fatal("lock")
	}
	l := s.Limits
	l.Saved = 2048 * MiB
	l.DraftHours = 18
	l.LogHours = 120
	_, e := s.DB.Exec("UPDATE settings SET value=? WHERE key='limits'", Canon(l))
	require(t, e)
	s.Close()
	s2, e := Open(s.Root, "", false)
	require(t, e)
	if s2.Limits != l {
		t.Fatal("preferences changed")
	}
	_, e = s2.DB.Exec("PRAGMA user_version=999")
	require(t, e)
	s2.Close()
	if _, e := Open(s.Root, "", false); e == nil {
		t.Fatal("future schema")
	}
	if _, e := Open(s.Root, "small", true); e == nil {
		t.Fatal("destructive init")
	}
}
func TestPolicyAndMigrationRollback(t *testing.T) {
	s := openTest(t)
	_, _, o := saveFixture(t, s, "preserve")
	path := filepath.Join(filepath.Dir(s.Root), "rollback")
	sum, e := s.Backup(path, "test", nil)
	require(t, e)
	// Both a mid-step fault and a failed end-of-step check must roll back.
	for _, sqlText := range []string{"ALTER TABLE records ADD COLUMN change INT; UPDATE absent SET a=1;", "CREATE TABLE interrupted(id TEXT);", "PRAGMA user_version=3; DELETE FROM settings; SELECT * FROM absent;"} {
		e = s.Tx(func(tx *sql.Tx) error { return migration(tx, currentVersion, sqlText) })
		if e == nil {
			t.Fatal("failed migration accepted")
		}
		var v int
		require(t, s.DB.QueryRow("PRAGMA user_version").Scan(&v))
		if v != currentVersion || !s.Valid(o) {
			t.Fatal("previous state not intact")
		}
	}
	db := filepath.Join(s.Root, "catalog.sqlite")
	s.Close()
	before, e := os.ReadFile(db)
	require(t, e)
	bad := []string{`{"unknown":true}`, `{"columns":129}`, `{"profile":"large"}`, `{"saved":2147483648}`, `{"reserve":268435456}`, `null`}
	for _, v := range bad {
		if _, e := Policy(s.Root, []byte(v), "", ""); e == nil {
			t.Fatal(v)
		}
	}
	patch := []byte(`{"saved":32768,"cacheMiB":0,"logHours":48,"draftHours":2}`)
	review, e := Policy(s.Root, patch, "", "")
	require(t, e)
	after, e := os.ReadFile(db)
	require(t, e)
	if review["savedExcess"].(int64) <= 0 || !bytes.Equal(before, after) {
		t.Fatal("unsafe preview")
	}
	if _, e = Policy(s.Root, patch, review["revision"].(string), ""); !errors.Is(e, ErrConflict) {
		t.Fatal("missing rollback")
	}
	_, e = Policy(s.Root, patch, review["revision"].(string), sum)
	require(t, e)
	r, e := Open(s.Root, "", false)
	require(t, e)
	defer r.Close()
	if !r.Valid(o) || r.Limits.CacheMiB != 0 || r.Limits.DraftHours != 2 || r.Space().Warning != "CAPACITY" {
		t.Fatal("policy not applied safely")
	}
	if _, e = r.Reserve(1, 1); e == nil {
		t.Fatal("over capacity")
	}
}

func TestEarlierHeaderLocation(t *testing.T) {
	s := openTest(t)
	dataset, _, raw := saveFixture(t, s, "synthetic")
	for n := range 2 {
		id := ID()
		v := &Validation{ID: ID(), State: "failed", Schema: Schema{Format: "csv@1.0.0"}, Error: &Fault{Code: "CSV", Records: []int{n}}}
		d := Draft{ID: id, Dataset: dataset, Raw: raw, Validation: v}
		require(t, s.Tx(func(tx *sql.Tx) error { return Put(tx, id, "draft", dataset, d, Now()+600) }))
		var decoded Draft
		require(t, Get(s.DB, id, "draft", &decoded))
		if len(decoded.Validation.Error.Records) != n {
			t.Error("wrong record location")
		}
		var b []byte
		require(t, s.DB.QueryRow("SELECT doc FROM records WHERE id=?", id).Scan(&b))
		if !bytes.Equal(b, Canon(d)) {
			t.Fatal("read modified stored bytes")
		}
	}
}

func TestSmallRetentionLimits(t *testing.T) {
	s := openTest(t)
	s.Close()
	for _, patch := range []string{`{"draftHours":7}`, `{"logHours":73}`, `{"queue":null}`, `{"cacheMiB":null}`, `{"reserve":9223372036854775807}`} {
		if _, err := Policy(s.Root, []byte(patch), "", ""); err == nil {
			t.Errorf("unsafe review %s", patch)
		}
	}
	for _, patch := range []string{`{}`, `{"draftHours":6,"logHours":72,"queue":0,"cacheMiB":0}`} {
		if _, err := Policy(s.Root, []byte(patch), "", ""); err != nil {
			t.Error(err)
		}
	}
	s, e := Open(s.Root, "", false)
	require(t, e)
	old := s.Limits
	old.DraftHours, old.LogHours = 21, 150
	_, e = s.DB.Exec("UPDATE settings SET value=? WHERE key='limits'", Canon(old))
	require(t, e)
	s.Close()
	review, e := Policy(s.Root, []byte(`{"columns":60}`), "", "")
	require(t, e)
	if review["previous"].(Limits) != old || review["proposed"].(Limits).LogHours != 150 || review["proposed"].(Limits).DraftHours != 21 {
		t.Fatal("changed earlier policy")
	}
	for _, patch := range []string{`{"draftHours":22}`, `{"logHours":151}`} {
		if _, err := Policy(s.Root, []byte(patch), "", ""); err == nil {
			t.Errorf("expanded earlier policy %s", patch)
		}
	}
}

func TestTemporaryDeadlineReview(t *testing.T) {
	s := openTest(t)
	d, v, permanent := saveFixture(t, s, "permanent")
	old, err := s.Save(bytes.NewBufferString("shared temporary"), MiB)
	require(t, err)
	live, err := s.Save(bytes.NewBufferString("recent review"), MiB)
	require(t, err)
	const hour = int64(3600)
	now := Now()
	change := deadlineReview{OldHours: 6, NewHours: 2}
	var preview Cleanup
	require(t, s.Tx(func(tx *sql.Tx) error {
		// Two drafts reach their inactivity cutoffs at the same second.
		// They share one temporary object. One also reaches a saved object.
		for _, id := range []string{"first", "second"} {
			if err := Put(tx, id, "draft", d, Map{}, now+4*hour); err != nil {
				return err
			}
			if err := Attach(tx, id, "raw", old); err != nil {
				return err
			}
		}
		if err := Attach(tx, "first", "material", permanent); err != nil {
			return err
		}
		if err := Put(tx, "link", "export", d, Map{}, now+4*hour, v); err != nil {
			return err
		}
		// Old creation times must not cause the deletion of newly reviewed
		// drafts when a previous policy was stricter than the current one.
		for id, doc := range map[string]Map{
			"sync":     {"reviewed": now - hour},
			"queued":   {"validation": Map{"created": now - hour}},
			"boundary": {"reviewed": now - 2*hour + 1},
			"old":      {"reviewed": now - 3*hour},
		} {
			if err := Put(tx, id, "draft", d, doc, now+hour/2); err != nil {
				return err
			}
			if err := Attach(tx, id, "raw", live); err != nil {
				return err
			}
		}
		if _, err := tx.Exec("UPDATE records SET created=? WHERE kind IN ('draft','export')", now-2*hour); err != nil {
			return err
		}
		if _, err := tx.Exec("UPDATE records SET created=? WHERE id IN ('old','sync','queued','boundary')", now-4*hour); err != nil {
			return err
		}
		return nil
	}))
	require(t, s.Tx(func(tx *sql.Tx) error {
		var err error
		preview, _, err = s.candidates(tx, now, false, &change)
		return err
	}))
	if preview.Classes["draft"].Count != 3 || preview.Classes["export"].Count != 1 || preview.Classes["unreferenced"] != (Class{Count: 1, Bytes: old.Bytes}) || len(change.Changes) != 5 {
		t.Fatalf("unexpected expiration projection %+v %+v", preview, change)
	}
	untouched, err := s.cleanupAt(true, "", false, now)
	require(t, err)
	if len(untouched.Classes) != 0 || !s.Valid(old) {
		t.Fatal("policy preview changed data")
	}
	require(t, s.Tx(func(tx *sql.Tx) error {
		for _, item := range change.Changes {
			if item.ID == "sync" || item.ID == "queued" {
				t.Fatal("renewed activity lost")
			}
			if _, err := tx.Exec("UPDATE records SET expires=? WHERE id=?", item.Next, item.ID); err != nil {
				return err
			}
		}
		return nil
	}))
	applied, err := s.cleanupAt(false, preview.Revision, false, now)
	require(t, err)
	if Digest(applied) != Digest(preview) || s.Valid(old) || !s.Valid(permanent) || !s.Valid(live) {
		t.Fatal("estimated bytes or references differ")
	}
	next, err := s.cleanupAt(true, "", false, now+1)
	require(t, err)
	if next.Classes["draft"].Count != 1 || next.Classes["unreferenced"].Bytes != 0 {
		t.Fatal("one-second boundary or shared live bytes lost")
	}
}
