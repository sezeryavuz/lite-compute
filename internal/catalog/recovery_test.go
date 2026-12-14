// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"errors"
	"io"
	"os"
	"path/filepath"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestRecoveryGraceAndCounts(t *testing.T) {
	s := openTest(t)
	_, _, permanent := saveFixture(t, s, "preserve")
	now := Now()
	partial := filepath.Join(s.Root, "staging", "lc-3122195289")
	unrecognized := filepath.Join(s.Root, "staging", "lc-note")
	sized(t, partial, 34, now)
	sized(t, unrecognized, 42, now-86400)
	probe := filepath.Join(s.Root, "scratch", "lc-probe-123")
	extra := filepath.Join(s.Root, "scratch", "lc-probe-123-")
	require(t, os.Mkdir(probe, 0700))
	require(t, os.Mkdir(extra, 0700))
	dir, e := s.Scratch()
	require(t, e)
	sized(t, filepath.Join(dir, "scratch"), 1, now)
	_, e = s.DB.Exec("INSERT INTO ledger VALUES('sample','fixture','read','',?,0,'pending')", now*1000)
	require(t, e)
	root := s.Root
	s.Close()
	s, e = Open(root, "", false)
	require(t, e)
	defer s.Close()
	event, e := s.LastRecovery()
	require(t, e)
	if event == nil || event.Staged != 1 || event.Scratch != 2 || event.Requests != 1 || event.Time < now {
		t.Fatal(event)
	}
	if _, e = os.Stat(dir); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("retained scratch")
	}
	if _, e = os.Stat(probe); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("retained probe")
	}
	if _, e = os.Stat(extra); e != nil {
		t.Fatal("unrecognized scratch removed")
	}
	for _, pressure := range []bool{false, true} {
		c, e := s.cleanupAt(false, "", pressure, now+graceSeconds-1)
		require(t, e)
		if c.Classes["interrupted"].Count != 0 || s.Space().Staging != 76 {
			t.Fatal("early purge")
		}
	}
	c, e := s.cleanupAt(true, "", true, now+graceSeconds)
	require(t, e)
	if c.Classes["interrupted"] != (Class{Count: 1, Bytes: 34}) || s.Space().Staging != 76 {
		t.Fatal("bad preview")
	}
	_, e = s.cleanupAt(false, c.Revision, true, now+graceSeconds)
	require(t, e)
	if s.Space().Staging != 42 || !s.Valid(permanent) {
		t.Fatal("incorrect partial-write reclamation")
	}
	if _, e = os.Stat(unrecognized); e != nil {
		t.Fatal("unknown file removed")
	}
	_, e = s.cleanupAt(false, "", false, event.Time+72*3600)
	require(t, e)
	var records int
	require(t, s.DB.QueryRow("SELECT count(*) FROM events WHERE kind='recovery'").Scan(&records))
	if records != 0 {
		t.Fatal("recovery diagnostics did not expire")
	}
}

func TestCleanupCannotRemoveSlowWriter(t *testing.T) {
	s := openTest(t)
	reader, writer := io.Pipe()
	defer writer.Close()
	defer reader.Close()
	finished := make(chan error, 1)
	go func() {
		_, e := s.Save(reader, MiB)
		finished <- e
	}()
	_, e := writer.Write([]byte("part"))
	require(t, e)
	c, e := s.cleanupAt(false, "", true, time.Now().Add(48*time.Hour).Unix())
	require(t, e)
	if c.Classes["interrupted"].Count != 0 {
		t.Fatal("active write targeted")
	}
	_, e = writer.Write([]byte("two"))
	require(t, e)
	require(t, writer.Close())
	require(t, <-finished)
}
