// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Startup observations contain counts only. Keep a short history without
// recording file names, identifiers, parameters, errors or provider data.
type Recovery struct {
	Time       int64 `json:"time"`
	Scratch    int   `json:"scratch"`
	Staged     int   `json:"staged"`
	Queued     int   `json:"queued"`
	Running    int   `json:"running"`
	Cancelling int   `json:"cancelling"`
	Requests   int   `json:"requests"`
}

const graceSeconds = 3600
const abandoned = "interrupted-"

func tempName(s string) bool {
	n, ok := strings.CutPrefix(s, "lc-")
	return ok && len(n) > 0 && len(n) <= 10 && strings.Trim(n, "0123456789") == ""
}

// Called only under the exclusive startup lock after checking every link.
// A new staging file cannot have a catalogue pointer. Classify abandoned
// partial writes here so that expiry never touches a live writer, even if
// the server clock advances or the upload takes longer than one hour.
func (s *Store) recoverFiles() error {
	event := Recovery{Time: Now()}
	if e := s.DB.QueryRow(`WITH active(state) AS (
        SELECT json_extract(CAST(doc AS TEXT), '$.state') FROM records WHERE kind='job'
        UNION ALL
        SELECT json_extract(CAST(doc AS TEXT),'$.validation.state') FROM records WHERE kind='draft' AND expires>?)
        SELECT count(*) FILTER (WHERE state='queued'), count(*) FILTER (WHERE state='running'),
        count(*) FILTER (WHERE state='cancelling'), (SELECT count(*) FROM ledger WHERE state='pending')
        FROM active`, event.Time).Scan(&event.Queued, &event.Running, &event.Cancelling, &event.Requests); e != nil {
		return e
	}
	for _, name := range []string{"scratch", "staging"} {
		root := filepath.Join(s.Root, name)
		list, e := os.ReadDir(root)
		if e != nil {
			return e
		}
		changed := false
		for _, entry := range list {
			probe := name == "scratch" && strings.HasPrefix(entry.Name(), "lc-probe-") && tempName("lc-"+strings.TrimPrefix(entry.Name(), "lc-probe-"))
			if !tempName(entry.Name()) && !probe {
				continue
			}
			path := filepath.Join(root, entry.Name())
			if name == "scratch" {
				if !entry.IsDir() {
					return ErrStorage
				}
				if e := os.RemoveAll(path); e != nil {
					return e
				}
				event.Scratch++
			} else {
				info, e := entry.Info()
				if e != nil || !info.Mode().IsRegular() {
					return ErrStorage
				}
				if e := os.Rename(path, filepath.Join(root, abandoned+ID())); e != nil {
					return e
				}
				event.Staged++
			}
			changed = true
		}
		if changed && syncDir(root) != nil {
			return ErrStorage
		}
	}
	if event == (Recovery{Time: event.Time}) {
		return nil
	}
	return s.Tx(func(tx *sql.Tx) error {
		if _, e := tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "recovery", event.Time, string(Canon(event))); e != nil {
			return e
		}
		_, e := tx.Exec("DELETE FROM events WHERE kind='recovery' AND rowid NOT IN (SELECT rowid FROM events WHERE kind='recovery' ORDER BY rowid DESC LIMIT 128)")
		return e
	})
}

func (s *Store) LastRecovery() (*Recovery, error) {
	var b []byte
	now := Now()
	e := s.DB.QueryRow("SELECT target FROM events WHERE kind='recovery' AND time>? AND time<=? ORDER BY rowid DESC LIMIT 1", now-int64(s.Limits.LogHours)*3600, now).Scan(&b)
	if errors.Is(e, sql.ErrNoRows) {
		return nil, nil
	}
	var event Recovery
	if e != nil || Decode(b, &event) != nil {
		return nil, ErrStorage
	}
	return &event, nil
}

func (s *Store) stagedCandidates(w *sweep, c *Cleanup, now int64) error {
	files, e := os.ReadDir(filepath.Join(s.Root, "staging"))
	if e != nil {
		return e
	}
	for _, entry := range files {
		suffix, ok := strings.CutPrefix(entry.Name(), abandoned)
		if !ok || !validID(suffix) {
			continue
		}
		f, e := entry.Info()
		if e != nil || !f.Mode().IsRegular() {
			return ErrStorage
		}
		if f.ModTime().Unix() > now-graceSeconds {
			continue
		}
		w.Files = append(w.Files, disposable{filepath.Join("staging", entry.Name()), f.ModTime().Unix(), f.Size()})
		c.add("interrupted", f.Size())
	}
	return nil
}
