// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"io"
	"os"
	"path/filepath"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func validPolicy(l Limits) bool {
	p, ok := Profiles[l.Profile]
	return ok && l.Source > 0 && l.Source <= p.Source && l.Expanded >= l.Source && l.Expanded <= p.Expanded &&
		l.Rows > 0 && l.Rows <= p.Rows && l.Columns > 0 && l.Columns <= p.Columns && l.Buffer > 0 && l.Buffer <= p.Buffer &&
		l.Saved > 0 && l.Saved <= 1<<40 && l.Reserve >= min(p.Reserve, 512*MiB) && l.Reserve <= MaxJSONInteger && l.Scratch > 0 && l.Scratch <= p.Scratch &&
		l.Slots > 0 && l.Slots <= p.Slots && l.Queue >= 0 && l.Queue <= p.Queue && l.Deadline > 0 && l.Deadline <= p.Deadline &&
		l.Attempts > 0 && l.Attempts <= p.Attempts && l.Versions > 0 && l.Versions <= p.Versions &&
		l.V > 0 && l.V <= p.V && l.X > 0 && l.X <= p.X && l.Cells > 0 && l.Cells <= p.Cells &&
		l.DraftHours > 0 && l.DraftHours <= 24 && l.LogHours > 0 && l.LogHours <= 336 && l.CacheMiB >= 0 && l.CacheMiB <= 16
}

type Snapshot struct {
	Format    string   `json:"format"`
	Library   string   `json:"library"`
	Time      int64    `json:"time"`
	Schema    string   `json:"schema"`
	Build     string   `json:"build"`
	Methods   []string `json:"methods"`
	Limits    Limits   `json:"limits"`
	Catalogue Object   `json:"catalogue"`
	Objects   []Object `json:"objects"`
}

type suppression struct {
	ID, Kind string
	Time     int64
	Target   string
}
type operation struct {
	Key, Intent string
	Status      int
	Target      string
	Expires     int64
}
type debit struct {
	ID, Provider, Op, Search string
	Time, Bytes              int64
	State                    string
}
type cooldown struct {
	Bucket         string
	Until, Strikes int64
}
type Controls struct {
	Library    string
	Time       int64
	Events     []suppression
	Operations []operation
	Ledger     []debit
	Pauses     []cooldown
}

func (s *Store) identity() (string, error) {
	var b []byte
	if s.DB.QueryRow("SELECT value FROM settings WHERE key='library'").Scan(&b) != nil || len(b) != 26 {
		return "", ErrStorage
	}
	return string(b), nil
}
func (s *Store) Drained() bool {
	var n int
	return s.DB.QueryRow(`SELECT (SELECT count(*) FROM records WHERE kind='job' AND json_extract(CAST(doc AS TEXT),'$.state') IN ('queued','running','cancelling'))+(SELECT count(*) FROM records WHERE kind='draft' AND json_extract(CAST(doc AS TEXT),'$.validation.state') IN ('queued','running','cancelling'))+(SELECT count(*) FROM ledger WHERE state='pending')`).Scan(&n) == nil && n == 0
}
func writePrivate(file string, b []byte, reserve int64) error {
	w, e := recoveryFile(file, int64(len(b)), reserve)
	if e != nil {
		return e
	}
	defer w.file.Close()
	if _, e = w.Write(b); e != nil {
		return e
	}
	if e = w.finish(); e != nil {
		return e
	}
	return syncDir(filepath.Dir(file))
}

// ExportControls is intentionally separate from a scientific snapshot. Keep
// the latest verified copy in an independent, access-controlled location.
func (s *Store) ExportControls(file string) (string, error) {
	file, e := outside(s.Root, file)
	if e != nil {
		return "", e
	}

	id, e := s.identity()
	if e != nil {
		return "", e
	}
	c := Controls{Library: id, Time: Now()}
	e = s.Tx(func(tx *sql.Tx) error {
		if err := CheckProviderDebits(tx); err != nil {
			return err
		}
		read := func(q string, scan func(*sql.Rows) error) error {
			r, e := tx.Query(q)
			if e != nil {
				return e
			}
			defer r.Close()
			for r.Next() {
				if e = scan(r); e != nil {
					return e
				}
			}
			return r.Err()
		}
		if e := read("SELECT * FROM events WHERE kind IN ('deleted','revoked') ORDER BY rowid", func(r *sql.Rows) error {
			var x suppression
			e := r.Scan(&x.ID, &x.Kind, &x.Time, &x.Target)
			c.Events = append(c.Events, x)
			return e
		}); e != nil {
			return e
		}
		if e := read("SELECT * FROM operations ORDER BY rowid", func(r *sql.Rows) error {
			var x operation
			e := r.Scan(&x.Key, &x.Intent, &x.Status, &x.Target, &x.Expires)
			c.Operations = append(c.Operations, x)
			return e
		}); e != nil {
			return e
		}
		if e := read("SELECT * FROM ledger ORDER BY rowid", func(r *sql.Rows) error {
			var x debit
			e := r.Scan(&x.ID, &x.Provider, &x.Op, &x.Search, &x.Time, &x.Bytes, &x.State)
			c.Ledger = append(c.Ledger, x)
			return e
		}); e != nil {
			return e
		}
		// A newer restriction may extend beyond the mandatory day after
		// restore. An older snapshot cannot reconstruct the unused amount.
		// Export a pause through the last active reset using the original
		// control format, so even a rollback inherits the safe boundary.
		if e := read("SELECT key,value FROM settings WHERE key GLOB 'feedback:*' ORDER BY key", func(r *sql.Rows) error {
			var key string
			var data []byte
			if e := r.Scan(&key, &data); e != nil {
				return e
			}
			window, ok := ReadProviderWindow(data)
			if !ok || key != "feedback:zenodo" {
				return ErrStorage
			}
			if window.Until > (c.Time+86400)*1000 {
				c.Pauses = append(c.Pauses, cooldown{Bucket: "zenodo", Until: window.Until})
			}
			return nil
		}); e != nil {
			return e
		}
		return read("SELECT * FROM cooldown ORDER BY rowid", func(r *sql.Rows) error {
			var x cooldown
			e := r.Scan(&x.Bucket, &x.Until, &x.Strikes)
			if x.Until < 0 || x.Strikes < 0 || x.Strikes > MaxJSONInteger {
				return ErrStorage
			}
			x.Until = min(x.Until, LastProviderTime)
			c.Pauses = append(c.Pauses, x)
			return e
		})
	})
	if e != nil {
		return "", e
	}
	b := Canon(c)
	if len(b) > 64*MiB {
		return "", ErrStorage
	}
	if e = writePrivate(file, b, s.Limits.Reserve); e != nil {
		return "", e
	}
	return Sum(b), nil
}

func copyVerified(src, dst string, o Object, reserve int64) error {
	info, e := os.Lstat(src)
	if e != nil || !info.Mode().IsRegular() || info.Size() != o.Bytes || o.Bytes < 0 || o.Bytes > 1<<40 {
		return ErrStorage
	}
	input, e := os.Open(src)
	if e != nil {
		return e
	}
	defer input.Close()
	f, e := recoveryFile(dst, o.Bytes, reserve)
	if e != nil {
		return e
	}
	defer f.file.Close()
	digest, n, e := Hash(io.TeeReader(io.LimitReader(input, o.Bytes+1), f))
	if e != nil || digest != o.SHA || n != o.Bytes {
		return ErrStorage
	}
	return f.finish()
}

// Keep the first copy inside private scratch. Only the filtered catalogue
// leaves the library. Two named destinations avoid a hidden temporary
// database for an in-place VACUUM. A crash leaves at most a disposable
// worker directory that is recognized by the next checked startup.
func (s *Store) filteredCopy(dst string) (err error) {
	work, e := s.Scratch()
	if e != nil {
		return ErrStorage
	}
	defer func() {
		if os.RemoveAll(work) != nil || syncDir(filepath.Dir(work)) != nil {
			err = ErrStorage
		}
	}()
	stage := filepath.Join(work, "catalog.sqlite")
	if _, e = s.DB.Exec("VACUUM INTO ?", stage); e != nil {
		return ErrStorage
	}
	db, e := catalogueConnection(stage)
	if e != nil {
		return ErrStorage
	}
	defer db.Close()
	if !verifiedLayout(db, s.schema) {
		return ErrStorage
	}
	for _, stmt := range []string{"DELETE FROM records WHERE kind IN ('draft','export')", "DELETE FROM objects WHERE NOT EXISTS(SELECT 1 FROM parts WHERE object=objects.id)"} {
		if _, e = db.Exec(stmt); e != nil {
			return ErrStorage
		}
	}
	current := s.Space()
	if current.Admission < current.Catalogue+8*MiB || !externalSpace(filepath.Dir(dst), current.Objects+current.Catalogue, s.Limits.Reserve) {
		return ErrStorage
	}
	if _, e = db.Exec("VACUUM INTO ?", dst); e != nil {
		return ErrStorage
	}
	return db.Close()
}

func (s *Store) Backup(dst, build string, methods []string) (string, error) {
	if !s.Drained() || s.Verify() != nil {
		return "", ErrStorage
	}
	id, e := s.identity()
	if e != nil {
		return "", e
	}
	m := Snapshot{Format: "litecompute-backup@1", Library: id, Time: Now(), Build: build, Methods: methods, Schema: schemaHash(s.schema), Limits: s.Limits}
	dst, e = outside(s.Root, dst)
	if e != nil {
		return "", e
	}
	dir := filepath.Dir(dst)
	x := s.Space()
	// The final backup event needs the ordinary control allowance. Reject
	// before starting the first copy if the control tier is already full.
	if s.SpaceUnsafe() || x.Available+x.SavedControl < 4096+controlFloor(s.Limits.Saved)/8 ||
		!externalSpace(dir, x.Objects+3*x.Catalogue, s.Limits.Reserve) || x.Admission < 3*x.Catalogue+8*MiB {
		return "", ErrStorage
	}
	if os.Mkdir(dst, 0700) != nil || os.Mkdir(filepath.Join(dst, "objects"), 0700) != nil {
		return "", ErrStorage
	}
	file := filepath.Join(dst, "catalog.sqlite")
	if e = s.filteredCopy(file); e != nil {
		return "", e
	}
	db, e := catalogueConnection(file)
	if e != nil {
		return "", e
	}
	defer db.Close()
	if !verifiedLayout(db, s.schema) {
		return "", ErrStorage
	}
	rows, e := db.Query("SELECT id,sha,bytes FROM objects ORDER BY id")
	if e != nil {
		return "", e
	}
	for rows.Next() {
		var obj Object
		if rows.Scan(&obj.ID, &obj.SHA, &obj.Bytes) != nil || s.Path(obj) == "" {
			rows.Close()
			return "", ErrStorage
		}
		m.Objects = append(m.Objects, obj)
	}
	if rows.Err() != nil || rows.Close() != nil || db.Close() != nil {
		return "", ErrStorage
	}
	f, e := os.Open(file)
	if e != nil {
		return "", e
	}
	m.Catalogue.ID = "catalog.sqlite"
	defer f.Close()
	m.Catalogue.SHA, m.Catalogue.Bytes, e = Hash(f)
	if e != nil || f.Sync() != nil || f.Close() != nil {
		return "", ErrStorage
	}
	b := Canon(m)
	if len(b) > 64*MiB || !freeBlocks(dst).fits(s.Limits.Reserve, int64(len(b)), m.Objects) {
		return "", ErrStorage
	}
	for _, o := range m.Objects {
		if e = copyVerified(s.Path(o), filepath.Join(dst, "objects", o.ID), o, s.Limits.Reserve); e != nil {
			return "", e
		}
	}
	if e = syncDir(filepath.Join(dst, "objects")); e != nil {
		return "", e
	}
	if e = writePrivate(filepath.Join(dst, "index.json"), b, s.Limits.Reserve); e != nil || syncDir(dir) != nil {
		return "", ErrStorage
	}
	digest := Sum(b)
	if e = s.Control(false, func(tx *sql.Tx) error {
		_, err := tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "backup", Now(), digest)
		return err
	}); e != nil {
		return "", e
	}
	return digest, nil
}

func readTrusted(file, checksum string, out any) error {
	i, e := os.Lstat(file)
	if e != nil || !i.Mode().IsRegular() || i.Size() > 64*MiB {
		return ErrStorage
	}
	b, e := os.ReadFile(file)
	if e != nil || Sum(b) != checksum || Decode(b, out) != nil {
		return ErrStorage
	}
	return nil
}
func (s *Store) reconcile(c Controls) error {
	// Validate supplied pauses before touching a restored library. Taking
	// a maximum first could conceal a stale or malformed restriction.
	for _, x := range c.Pauses {
		if x.Bucket != "*" && x.Bucket != "zenodo" || x.Until < 1 || x.Strikes < 0 || x.Strikes > MaxJSONInteger {
			return ErrStorage
		}
	}
	for _, x := range c.Events {
		if x.Kind == "deleted" {
			p, e := s.Removal(x.Target, true, "")
			if errors.Is(e, ErrInvisible) {
				continue
			}
			if e != nil {
				return e
			}
			if _, e = s.Removal(x.Target, false, p.Revision); e != nil {
				return e
			}
		} else if x.Kind != "revoked" {
			return ErrStorage
		}
	}
	return s.maintenanceTx(func(tx *sql.Tx) error {
		for _, x := range c.Events {
			if _, e := tx.Exec("INSERT OR IGNORE INTO events VALUES(?,?,?,?)", x.ID, x.Kind, x.Time, x.Target); e != nil {
				return e
			}
			if x.Kind == "revoked" {
				if _, e := tx.Exec("UPDATE datasets SET revoked=1 WHERE id=?", x.Target); e != nil {
					return e
				}
			}
		}
		for _, x := range c.Operations {
			if _, e := tx.Exec("INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?)", x.Key, x.Intent, x.Status, x.Target, x.Expires); e != nil {
				return e
			}
		}
		for _, x := range c.Ledger {
			r, e := tx.Exec("INSERT INTO ledger VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING", x.ID, x.Provider, x.Op, x.Search, x.Time, x.Bytes, x.State)
			if e != nil {
				return e
			}
			n, e := r.RowsAffected()
			if e != nil {
				return e
			}
			if n == 0 {
				// The drained snapshot contains only immutable final debits.
				// Two different amounts or times cannot share a reservation.
				var old debit
				err := tx.QueryRow("SELECT * FROM ledger WHERE id=?", x.ID).Scan(&old.ID, &old.Provider, &old.Op, &old.Search, &old.Time, &old.Bytes, &old.State)
				if err != nil || old != x {
					return ErrStorage
				}
			}
		}
		if err := CheckProviderDebits(tx); err != nil {
			return err
		}
		recovered := time.Now().UnixMilli()
		if _, e := tx.Exec("UPDATE ledger SET state='uncertain',time=max(time,?) WHERE state='pending'", recovered); e != nil {
			return e
		}
		for _, x := range append(c.Pauses, cooldown{"*", recovered + 86400000, 0}) {
			if _, e := tx.Exec(`INSERT INTO cooldown VALUES(?,?,?) ON CONFLICT(bucket) DO UPDATE SET until_ms=max(until_ms,excluded.until_ms),strikes=max(strikes,excluded.strikes)`, x.Bucket, min(x.Until, LastProviderTime), x.Strikes); e != nil {
				return e
			}
		}
		_, e := tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "restore", Now(), Digest(c))
		return e
	})
}

// Restore permits only a new private root. Any interruption leaves a marker
// which prevents service startup and preserves the failed state for inspection.
func Restore(root, from, indexSHA, controls, controlsSHA string) error {
	m, n, e := inspectSnapshot(from, indexSHA)
	var c Controls
	if e != nil || m.Schema != schemaHash(currentVersion) || readTrusted(controls, controlsSHA, &c) != nil || c.Library != m.Library || c.Time < m.Time || c.Time > Now()+60 {
		return ErrStorage
	}
	root, e = outside(from, root)
	if e != nil {
		return e
	}
	// An existing empty volume may be a separate mount. Check the actual
	// target filesystem and allow room for the journal and reconciliation.
	check := root
	if _, err := os.Lstat(root); errors.Is(err, os.ErrNotExist) {
		check = filepath.Dir(root)
	}
	controlsSize := int64(len(Canon(c)))
	if controlsSize > 64*MiB {
		return ErrStorage
	}
	work := 2*m.Catalogue.Bytes + 3*controlsSize
	if !freeBlocks(check).fits(m.Limits.Reserve, m.Catalogue.Bytes+work, m.Objects) {
		return ErrStorage
	}
	if e := os.Mkdir(root, 0700); e != nil && !errors.Is(e, os.ErrExist) {
		return e
	}
	d, e := os.Lstat(root)
	if e != nil || !d.IsDir() || d.Mode().Perm()&0077 != 0 {
		return ErrStorage
	}
	list, e := os.ReadDir(root)
	if e != nil || len(list) != 0 {
		return ErrStorage
	}
	if !externalSpace(root, n+work, m.Limits.Reserve) {
		return ErrStorage
	}
	marker := filepath.Join(root, "RESTORING")
	if e = writePrivate(marker, []byte(indexSHA), m.Limits.Reserve); e != nil {
		return e
	}
	for _, sub := range []string{"objects", "scratch", "staging", "cache", "diagnostics"} {
		if e = os.Mkdir(filepath.Join(root, sub), 0700); e != nil {
			return e
		}
	}
	if e = copyVerified(filepath.Join(from, "catalog.sqlite"), filepath.Join(root, "catalog.sqlite"), m.Catalogue, m.Limits.Reserve); e != nil {
		return e
	}
	for _, o := range m.Objects {
		if e = copyVerified(filepath.Join(from, "objects", o.ID), filepath.Join(root, "objects", o.ID), o, m.Limits.Reserve); e != nil {
			return e
		}
	}
	if syncDir(filepath.Join(root, "objects")) != nil || syncDir(root) != nil {
		return ErrStorage
	}
	if !externalSpace(root, work, m.Limits.Reserve) {
		return ErrStorage
	}
	s, e := open(root, "", false, true, false, "")
	if e != nil {
		return e
	}
	defer s.Close()
	id, e := s.identity()
	if e != nil || id != m.Library || s.Limits != m.Limits || !s.Drained() || s.reconcile(c) != nil || s.Verify() != nil {
		return ErrStorage
	}
	if !externalSpace(root, 0, m.Limits.Reserve) {
		return ErrStorage
	}
	if e = os.Remove(marker); e != nil {
		return e
	}
	return syncDir(root)
}
