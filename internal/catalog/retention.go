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

func (s *Store) candidates(tx *sql.Tx, now int64, pressure bool) (Cleanup, sweep, error) {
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
	rows, e := tx.Query("SELECT id, kind FROM records WHERE kind IN ('draft','export') AND expires>0 AND expires<=? ORDER BY id", now)
	if e != nil {
		return c, w, e
	}
	for rows.Next() {
		var id, kind string
		if rows.Scan(&id, &kind) != nil {
			rows.Close()
			return c, w, ErrStorage
		}
		c.add(kind, 0)
		w.Records = append(w.Records, id)
	}
	if e = rows.Err(); e != nil {
		return c, w, e
	}
	rows.Close()
	// Objects shared with a retained record stay live. A new file without a
	// catalogue entry may belong to an unfinished commit, so allow one hour.
	rows, e = tx.Query("SELECT id, EXISTS(SELECT 1 FROM parts JOIN records ON record=records.id WHERE object=objects.id AND NOT (kind IN ('draft','export') AND expires>0 AND expires<=?)) FROM objects", now)
	if e != nil {
		return c, w, e
	}
	refs := map[string]bool{}
	for rows.Next() {
		var id string
		var retained bool
		if rows.Scan(&id, &retained) != nil {
			rows.Close()
			return c, w, ErrStorage
		}
		refs[id] = retained
	}
	if e = rows.Err(); e != nil {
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
		if _, registered := refs[id]; !registered && f.ModTime().Unix() > now-graceSeconds {
			continue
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
		c, w, e = s.candidates(tx, now, pressure)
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
