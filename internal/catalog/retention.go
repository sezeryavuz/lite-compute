// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"cmp"
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"slices"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type Class struct {
	Count int   `json:"count"`
	Bytes int64 `json:"bytes"`
}
type Cleanup struct {
	Revision  string           `json:"revision"`
	Classes   map[string]Class `json:"classes"`
	Protected []string         `json:"protected"`
}
type disposable struct {
	Path           string
	Modified, Size int64
}
type sweep struct {
	Files   []disposable
	Records []string
	Orphans []string
}

func (c *Cleanup) add(class string, n int64) {
	x := c.Classes[class]
	x.Count++
	x.Bytes += n
	c.Classes[class] = x
}

// Only files produced by this library are eligible. Never follow links or
// treat clocks in the future as extending an artifact's lifetime.
func (s *Store) cacheCandidates(w *sweep, c *Cleanup, now int64, name string, hours int, capBytes int64) error {
	list, e := os.ReadDir(filepath.Join(s.Root, name))
	if e != nil {
		return e
	}
	files := []disposable{}
	for _, entry := range list {
		if !strings.HasPrefix(entry.Name(), "lc-") {
			continue
		}
		f, e := entry.Info()
		if e != nil || !f.Mode().IsRegular() {
			return ErrStorage
		}
		files = append(files, disposable{filepath.Join(name, f.Name()), f.ModTime().Unix(), f.Size()})
	}
	slices.SortFunc(files, func(a, b disposable) int {
		return cmp.Or(cmp.Compare(b.Modified, a.Modified), strings.Compare(a.Path, b.Path))
	})
	var kept int64
	for _, f := range files {
		if f.Modified > now || f.Modified <= now-int64(hours)*3600 || kept+f.Size > capBytes || capBytes == 0 {
			w.Files = append(w.Files, f)
			c.add(name, f.Size)
		} else {
			kept += f.Size
		}
	}
	return nil
}

type temporaryChange struct {
	ID             string
	Previous, Next int64
}

type deadlineReview struct {
	OldHours, NewHours int
	Changes            []temporaryChange
}

// A longer default applies to future work only. A shorter default can
// tighten a deadline but must never start the clock at a policy change.
func (r *deadlineReview) adjust(id string, created, reviewed, expires int64) int64 {
	if r.NewHours >= r.OldHours {
		return expires
	}
	// Older synchronous reviews did not persist an activity timestamp.
	// The old deadline bounds their last review from below.
	activity := max(created, reviewed, expires-int64(r.OldHours)*3600)
	limit := int64(r.NewHours) * 3600
	if activity >= expires-limit {
		return expires
	}
	next := activity + limit
	r.Changes = append(r.Changes, temporaryChange{ID: id, Previous: expires, Next: next})
	return next
}

func temporaryRecords(tx *sql.Tx, now int64, change *deadlineReview, c *Cleanup, w *sweep) (map[string]bool, error) {
	var rows *sql.Rows
	var err error
	if change == nil {
		rows, err = tx.Query("SELECT id,kind,0,0,expires FROM records WHERE kind IN ('draft','export') AND expires>0 AND expires<=? ORDER BY id", now)
	} else {
		rows, err = tx.Query(`SELECT id,kind,created,
        CASE WHEN kind='draft' THEN coalesce(json_extract(CAST(doc AS TEXT),'$.validation.created'),
            json_extract(CAST(doc AS TEXT),'$.reviewed'),0) ELSE 0 END,
        expires FROM records WHERE kind IN ('draft','export') AND expires>0 ORDER BY id`)
	}
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	due := map[string]bool{}
	for rows.Next() {
		var id, kind string
		var created, reviewed, expires int64
		if rows.Scan(&id, &kind, &created, &reviewed, &expires) != nil {
			return nil, ErrStorage
		}
		if change != nil && expires > now {
			expires = change.adjust(id, created, reviewed, expires)
		}
		if expires <= now {
			due[id] = true
			c.add(kind, 0)
			w.Records = append(w.Records, id)
		}
	}
	return due, rows.Err()
}

func (s *Store) candidates(tx *sql.Tx, now int64, pressure bool, adjustment *deadlineReview) (Cleanup, sweep, error) {
	c := Cleanup{Classes: map[string]Class{}, Protected: []string{"saved versions and results", "active work", "quota and retry windows", "access and deletion history", "unrecognized files"}}
	w := sweep{}
	if e := s.stagedCandidates(&w, &c, now); e != nil {
		return c, w, e
	}
	cache := int64(s.Limits.CacheMiB) * MiB
	if pressure {
		cache = 0
	}
	if e := s.cacheCandidates(&w, &c, now, "cache", 6, min(cache, 16*MiB)); e != nil {
		return c, w, e
	}
	if e := s.cacheCandidates(&w, &c, now, "diagnostics", s.Limits.LogHours, 10*MiB); e != nil {
		return c, w, e
	}
	due, e := temporaryRecords(tx, now, adjustment, &c, &w)
	if e != nil {
		return c, w, e
	}
	// The transaction excludes concurrent catalogue publication. A live
	// reservation protects an object even if the clock moves forward or
	// the writer pauses for longer than the crash recovery grace period.
	rows, e := tx.Query("SELECT objects.id, parts.record FROM objects LEFT JOIN parts ON parts.object=objects.id")
	if e != nil {
		return c, w, e
	}
	refs := map[string]bool{}
	for rows.Next() {
		var id string
		var record sql.NullString
		if rows.Scan(&id, &record) != nil {
			rows.Close()
			return c, w, ErrStorage
		}
		refs[id] = refs[id] || record.Valid && !due[record.String]
	}
	if e = rows.Err(); e != nil {
		rows.Close()
		return c, w, e
	}
	rows.Close()
	files, e := os.ReadDir(filepath.Join(s.Root, "objects"))
	if e != nil {
		return c, w, e
	}
	for _, entry := range files {
		id := entry.Name()
		if refs[id] || len(id) != 26 || strings.Trim(id, "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") != "" {
			continue
		}
		f, e := entry.Info()
		if e != nil || !f.Mode().IsRegular() {
			return c, w, ErrStorage
		}
		if _, registered := refs[id]; !registered {
			if _, live := s.publishing.Load(id); live || f.ModTime().Unix() > now-graceSeconds {
				continue
			}
		}
		w.Orphans = append(w.Orphans, id)
		w.Files = append(w.Files, disposable{filepath.Join("objects", id), f.ModTime().Unix(), f.Size()})
		c.add("unreferenced", f.Size())
	}
	c.Revision = Digest([]any{w, s.Limits, pressure})
	return c, w, nil
}

// A dry run uses a read-only transaction and never creates a review record.
// An empty revision is legal only for the service's policy expiration pass.
func (s *Store) Cleanup(preview bool, revision string, pressure bool) (Cleanup, error) {
	s.maintenance.Lock()
	defer s.maintenance.Unlock()
	return s.cleanupAt(preview, revision, pressure, Now())
}
func (s *Store) cleanupAt(preview bool, revision string, pressure bool, now int64) (Cleanup, error) {
	var c Cleanup
	var w sweep
	e := s.Tx(func(tx *sql.Tx) error {
		var e error
		c, w, e = s.candidates(tx, now, pressure, nil)
		if e != nil {
			return e
		}
		if preview {
			return nil
		}
		if revision != "" && revision != c.Revision {
			return ErrConflict
		}
		for _, id := range w.Records {
			if _, e = tx.Exec("DELETE FROM records WHERE id=? AND expires>0 AND expires<=?", id, now); e != nil {
				return e
			}
		}
		for _, id := range w.Orphans {
			if _, e = tx.Exec("DELETE FROM objects WHERE id=? AND NOT EXISTS(SELECT 1 FROM parts WHERE object=?)", id, id); e != nil {
				return e
			}
		}
		if _, e = tx.Exec("DELETE FROM events WHERE kind='recovery' AND (time<=? OR time>?)", now-int64(s.Limits.LogHours)*3600, now); e != nil {
			return e
		}
		if _, e = tx.Exec("DELETE FROM operations WHERE expires<=?", now); e != nil {
			return e
		}
		if len(w.Files)+len(w.Records) > 0 {
			_, e = tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "expired", now, c.Revision)
		}
		return e
	})
	if e != nil || preview {
		return c, e
	}
	for _, f := range w.Files {
		p := filepath.Join(s.Root, f.Path)
		info, err := os.Lstat(p)
		if errors.Is(err, os.ErrNotExist) {
			continue
		}
		if err != nil || !info.Mode().IsRegular() || info.Size() != f.Size || info.ModTime().Unix() != f.Modified {
			return c, ErrStorage
		}
		if os.Remove(p) != nil {
			return c, ErrStorage
		}
	}
	if len(w.Files) > 0 {
		for _, d := range []string{"objects", "staging", "cache", "diagnostics"} {
			if syncDir(filepath.Join(s.Root, d)) != nil {
				return c, ErrStorage
			}
		}
	}
	return c, nil
}

const descendants = `WITH RECURSIVE affected(id) AS (
 SELECT id FROM records WHERE dataset=? UNION SELECT child FROM parents JOIN affected ON parent=affected.id
) `

type Removal struct {
	Dataset     string         `json:"dataset"`
	Revision    string         `json:"revision"`
	Records     map[string]int `json:"records"`
	Objects     Class          `json:"objects"`
	AlsoAffects []string       `json:"alsoAffects"`
}

func (s *Store) Removal(dataset string, preview bool, revision string) (Removal, error) {
	s.maintenance.Lock()
	defer s.maintenance.Unlock()
	r := Removal{Dataset: dataset, Records: map[string]int{}}
	var unlinked []string
	e := s.Tx(func(tx *sql.Tx) error {
		var revoked int
		if tx.QueryRow("SELECT revoked FROM datasets WHERE id=?", dataset).Scan(&revoked) != nil {
			return ErrInvisible
		}
		rows, e := tx.Query(descendants+"SELECT id,kind,dataset FROM records WHERE id IN affected ORDER BY id", dataset)
		if e != nil {
			return e
		}
		var ids []string
		for rows.Next() {
			var id, kind, ds string
			if rows.Scan(&id, &kind, &ds) != nil {
				rows.Close()
				return ErrStorage
			}
			if ds != dataset && !slices.Contains(r.AlsoAffects, ds) {
				r.AlsoAffects = append(r.AlsoAffects, ds)
			}
			ids = append(ids, id)
			r.Records[kind]++
		}
		if e = rows.Err(); e != nil {
			return e
		}
		rows.Close()
		rows, e = tx.Query(descendants+`SELECT id,bytes FROM objects WHERE id IN (SELECT object FROM parts WHERE record IN affected)
 AND id NOT IN (SELECT object FROM parts WHERE record NOT IN affected) ORDER BY id`, dataset)
		if e != nil {
			return e
		}
		for rows.Next() {
			var id string
			var n int64
			if rows.Scan(&id, &n) != nil {
				rows.Close()
				return ErrStorage
			}
			r.Objects.Count++
			r.Objects.Bytes += n
			unlinked = append(unlinked, id)
		}
		if e = rows.Err(); e != nil {
			return e
		}
		rows.Close()
		r.Revision = Digest([]any{dataset, ids, unlinked, revoked})
		if preview {
			return nil
		}
		if r.Revision != revision {
			return ErrConflict
		}
		if _, e = tx.Exec(descendants+"DELETE FROM records WHERE id IN affected", dataset); e != nil {
			return e
		}
		if _, e = tx.Exec("DELETE FROM datasets WHERE id=?", dataset); e != nil {
			return e
		}
		for _, id := range unlinked {
			if _, e = tx.Exec("DELETE FROM objects WHERE id=?", id); e != nil {
				return e
			}
		}
		_, e = tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "deleted", Now(), dataset)
		return e
	})
	if e != nil || preview {
		return r, e
	}
	for _, id := range unlinked {
		if e := os.Remove(s.Path(Object{ID: id})); e != nil && !errors.Is(e, os.ErrNotExist) {
			return r, ErrStorage
		}
	}
	return r, syncDir(filepath.Join(s.Root, "objects"))
}
