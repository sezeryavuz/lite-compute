// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/runner"
	"github.com/sezeryavuz/lite-compute/migrations"
	"golang.org/x/sys/unix"
	_ "modernc.org/sqlite"
)

var ErrStorage = errors.New("storage unavailable")
var ErrInvisible = errors.New("object unavailable")
var ErrConflict = errors.New("revision changed")

type Store struct {
	DB                 *sql.DB
	Root               string
	Limits             Limits
	lock               *os.File
	mu                 sync.Mutex
	maintenance        sync.Mutex
	quarantine         atomic.Bool
	reserved, physical int64
}

func Open(root, profile string, init bool) (*Store, error) {
	return OpenBound(root, profile, init, "")
}
func OpenBound(root, profile string, init bool, library string) (*Store, error) {
	return open(root, profile, init, false, false, library)
}
func open(root, profile string, init, restoring, inspect bool, library string) (s *Store, err error) {
	root, err = filepath.Abs(root)
	if err != nil {
		return nil, err
	}
	if init {
		if err = os.MkdirAll(root, 0700); err != nil {
			return nil, err
		}
	}
	dir, err := os.Lstat(root)
	if err != nil || !dir.IsDir() || dir.Mode().Perm()&0077 != 0 {
		return nil, errors.New("use a private directory with mode 0700")
	}
	real, err := filepath.EvalSymlinks(root)
	if err != nil {
		return nil, err
	}
	s = &Store{Root: real}
	file := func(name string) string { return filepath.Join(real, name) }
	for _, name := range []string{"lock", "catalog.sqlite", "catalog.sqlite-journal", "objects", "scratch", "staging", "cache", "diagnostics"} {
		if f, e := os.Lstat(file(name)); e == nil && f.Mode()&os.ModeSymlink != 0 {
			return nil, ErrStorage
		}
	}
	if _, e := os.Lstat(file("RESTORING")); !restoring && !errors.Is(e, os.ErrNotExist) {
		return nil, errors.New("incomplete restore")
	}
	s.lock, err = os.OpenFile(file("lock"), os.O_RDWR|os.O_CREATE, 0600)
	if err != nil {
		return nil, err
	}
	st := s
	defer func() {
		if err != nil {
			st.Close()
		}
	}()
	if unix.Flock(int(s.lock.Fd()), unix.LOCK_EX|unix.LOCK_NB) != nil {
		return nil, errors.New("library busy")
	}
	dbPath := file("catalog.sqlite")
	_, err = os.Stat(dbPath)
	fresh := os.IsNotExist(err)
	if fresh {
		entries, e := os.ReadDir(real)
		if !init || e != nil || len(entries) != 1 {
			return nil, errors.New("initialization requires an explicitly new empty library")
		}
		var ok bool
		s.Limits, ok = Profiles[profile]
		if !ok {
			return nil, errors.New("unknown profile")
		}
		if profile == "small" && s.Free() < 3072*MiB {
			return nil, errors.New("initial space below 3 GiB")
		}
	} else if err != nil || init {
		return nil, errors.New("use an existing library without --init")
	}
	u := url.URL{Scheme: "file", Path: dbPath}
	s.DB, err = sql.Open("sqlite", u.String()+"?_pragma=foreign_keys(1)&_pragma=synchronous(FULL)&_pragma=journal_mode(DELETE)&_pragma=busy_timeout(2000)&_pragma=trusted_schema(OFF)&_txlock=immediate")
	if err != nil {
		return nil, err
	}
	s.DB.SetMaxOpenConns(1)
	if fresh {
		if err = s.Tx(func(tx *sql.Tx) error {
			if library == "" {
				library = ID()
			}
			if e := migration(tx, 0, migrations.Initial); e != nil {
				return e
			}
			_, e := tx.Exec("INSERT INTO settings VALUES('limits',?),('schema',?),('library',?),('policyVersion',?)", Canon(s.Limits), []byte(Sum([]byte(migrations.Initial))), []byte(library), []byte("1"))
			return e
		}); err != nil {
			return nil, err
		}
		for _, name := range []string{"objects", "scratch", "staging", "cache", "diagnostics"} {
			if err = os.Mkdir(file(name), 0700); err != nil {
				return nil, err
			}
		}
		if err = syncDir(real); err != nil {
			return nil, err
		}
	}
	var v int
	var b, sum []byte
	if s.DB.QueryRow("PRAGMA user_version").Scan(&v) != nil || v != 1 ||
		s.DB.QueryRow("SELECT value FROM settings WHERE key='schema'").Scan(&sum) != nil || string(sum) != Sum([]byte(migrations.Initial)) ||
		s.DB.QueryRow("SELECT value FROM settings WHERE key='limits'").Scan(&b) != nil || Decode(b, &s.Limits) != nil || !validPolicy(s.Limits) {
		return nil, errors.New("unsupported schema or policy, preserve library for recovery")
	}
	if library != "" {
		id, e := s.identity()
		if e != nil || library != id {
			return nil, errors.New("unexpected library binding")
		}
	}
	if profile != "" && profile != s.Limits.Profile {
		return nil, errors.New("stored policy differs")
	}
	if err = s.Verify(); err != nil {
		return nil, err
	}
	if inspect {
		return s, nil
	}
	for _, name := range []string{"scratch", "staging"} {
		list, e := os.ReadDir(file(name))
		if e != nil {
			return nil, e
		}
		for _, entry := range list {
			if strings.HasPrefix(entry.Name(), "lc-") {
				if err = os.RemoveAll(filepath.Join(file(name), entry.Name())); err != nil {
					return nil, err
				}
			}
		}
	}
	if _, err = s.Cleanup(false, "", false); err != nil {
		return nil, err
	}
	return s, nil
}
func (s *Store) Close() {
	if s.DB != nil {
		s.DB.Close()
	}
	if s.lock != nil {
		s.lock.Close()
	}
}
func (s *Store) Tx(f func(*sql.Tx) error) error {
	tx, e := s.DB.Begin()
	if e != nil {
		return e
	}
	defer tx.Rollback()
	if e = f(tx); e != nil {
		return e
	}
	return tx.Commit()
}
func (s *Store) Verify() (err error) {
	defer func() {
		if err != nil {
			s.quarantine.Store(true)
		}
	}()
	var ok string
	if s.DB.QueryRow("PRAGMA quick_check").Scan(&ok) != nil || ok != "ok" || s.DB.QueryRow("PRAGMA foreign_key_check").Scan(&ok) != sql.ErrNoRows {
		return ErrStorage
	}
	if e := s.verifyLinks(); e != nil {
		return e
	}
	rows, e := s.DB.Query("SELECT id,sha,bytes FROM objects WHERE EXISTS(SELECT 1 FROM parts WHERE object=objects.id)")
	if e != nil {
		return e
	}
	defer rows.Close()
	for rows.Next() {
		var obj Object
		if rows.Scan(&obj.ID, &obj.SHA, &obj.Bytes) != nil || !s.valid(obj) {
			return ErrStorage
		}
	}
	return rows.Err()
}
func (s *Store) Free() int64 {
	var fs unix.Statfs_t
	if unix.Statfs(s.Root, &fs) != nil {
		return 0
	}
	return int64(fs.Bavail) * int64(fs.Bsize)
}

type Space struct {
	Objects      int64  `json:"objects"`
	Catalogue    int64  `json:"catalogue"`
	Drafts       int64  `json:"drafts"`
	Disconnected int64  `json:"unreferenced"`
	Cache        int64  `json:"cache"`
	Diagnostics  int64  `json:"diagnostics"`
	Available    int64  `json:"available"`
	Admission    int64  `json:"diskAvailable"`
	Raw          int64  `json:"raw"`
	Material     int64  `json:"material"`
	Detail       int64  `json:"detail"`
	Versions     int    `json:"versions"`
	Attempts     int    `json:"attempts"`
	Saved        int64  `json:"saved"`
	Reserved     int64  `json:"reserved"`
	Physical     int64  `json:"physical"`
	Free         int64  `json:"free"`
	Scratch      int64  `json:"scratch"`
	Journal      int64  `json:"journal"`
	Staging      int64  `json:"staging"`
	Warning      string `json:"warning"`
}

func (s *Store) space() Space {
	size := func(name string) int64 { return runner.Size(filepath.Join(s.Root, name)) }
	x := Space{Catalogue: size("catalog.sqlite"), Cache: size("cache"), Diagnostics: size("diagnostics"), Reserved: s.reserved, Physical: s.physical, Free: s.Free(), Scratch: size("scratch"), Staging: size("staging"), Journal: size("catalog.sqlite-journal")}
	var linked int64
	err := s.DB.QueryRow(`WITH counted AS (
 SELECT o.id,bytes,min(p.role) AS role,min(r.kind='draft') AS draft FROM objects o JOIN parts p ON object=o.id JOIN records r ON r.id=record GROUP BY o.id)
 SELECT coalesce(sum(bytes),0),coalesce(sum(bytes) FILTER(WHERE draft),0),
 coalesce(sum(bytes) FILTER(WHERE NOT draft AND role='raw'),0),coalesce(sum(bytes) FILTER(WHERE NOT draft AND role='material'),0),
 coalesce(sum(bytes) FILTER(WHERE NOT draft AND role='detail'),0),(SELECT count(*) FROM records WHERE kind='version'),(SELECT count(*) FROM records WHERE kind='job') FROM counted`).
		Scan(&linked, &x.Drafts, &x.Raw, &x.Material, &x.Detail, &x.Versions, &x.Attempts)
	if err != nil {
		s.quarantine.Store(true)
	}
	x.Disconnected = max(0, size("objects")-linked)
	x.Objects = linked - x.Drafts
	x.Saved = x.Objects + x.Catalogue
	x.Available = s.Limits.Saved - x.Saved - x.Drafts - x.Disconnected - x.Reserved
	x.Admission = x.Free - x.Physical - s.Limits.Reserve
	switch {
	case s.quarantine.Load():
		x.Warning = "QUARANTINE"
	case x.Saved >= s.Limits.Saved || x.Free <= s.Limits.Reserve:
		x.Warning = "CAPACITY"
	case x.Saved*100 >= s.Limits.Saved*95:
		x.Warning = "CLEAN_DISPOSABLE"
	case x.Saved*100 >= s.Limits.Saved*80:
		x.Warning = "STORAGE_HIGH"
	}
	return x
}
func (s *Store) Space() Space { s.mu.Lock(); defer s.mu.Unlock(); return s.space() }
func (s *Store) Reserve(saved, temp int64) (func(), error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	x := s.space()
	if s.quarantine.Load() {
		return nil, ErrStorage
	}
	if x.Saved*100 >= s.Limits.Saved*95 {
		if _, e := s.Cleanup(false, "", true); e != nil {
			return nil, e
		}
		x = s.space()
	}
	if saved < 0 || temp < 0 || saved > x.Available {
		return nil, Fail("SAVED_LIMIT", "Export or deliberately remove data before writing.")
	}
	// Include rollback pages and metadata growth even for an empty worker output.
	if temp > x.Admission || saved > x.Admission-temp-8*MiB {
		return nil, Fail("DISK_RESERVE", "Free disk space or reduce the workload.")
	}
	physical := saved + temp + 8*MiB
	if physical < 0 || physical > x.Free-s.Limits.Reserve-x.Physical {
		return nil, Fail("DISK_RESERVE", "Free disk space or reduce the workload.")
	}
	s.reserved += saved
	s.physical += physical
	return sync.OnceFunc(func() { s.mu.Lock(); defer s.mu.Unlock(); s.reserved -= saved; s.physical -= physical }), nil
}
func syncDir(name string) error {
	d, e := os.Open(name)
	if e != nil {
		return e
	}
	defer d.Close()
	return d.Sync()
}
func (s *Store) Scratch() (string, error) {
	return os.MkdirTemp(filepath.Join(s.Root, "scratch"), "lc-")
}
func (s *Store) Path(o Object) string {
	if !validID(o.ID) {
		return ""
	}
	return filepath.Join(s.Root, "objects", o.ID)
}

// Quarantine stops admission after a failed terminal write. Recovery
// requires a new exclusive integrity check before any work can resume.
func (s *Store) Quarantine()       { s.quarantine.Store(true) }
func (s *Store) SpaceUnsafe() bool { return s.quarantine.Load() }
func (s *Store) Healthy() bool {
	return !s.quarantine.Load() && s.DB.Ping() == nil && s.Free() >= s.Limits.Reserve
}
func (s *Store) Valid(o Object) bool {
	if s.valid(o) {
		return true
	}
	var n int
	// A concurrent deletion is expected. A corrupt referenced file is not.
	if s.DB.QueryRow("SELECT count(*) FROM parts WHERE object=?", o.ID).Scan(&n) != nil || n > 0 {
		s.quarantine.Store(true)
	}
	return false
}
func (s *Store) valid(o Object) bool {
	p := s.Path(o)
	st, e := os.Lstat(p)
	if e != nil || !st.Mode().IsRegular() || st.Size() != o.Bytes {
		return false
	}
	f, e := os.Open(p)
	if e != nil {
		return false
	}
	defer f.Close()
	sum, n, e := Hash(f)
	return e == nil && sum == o.SHA && n == o.Bytes
}

type Object struct {
	ID    string `json:"id"`
	SHA   string `json:"sha256"`
	Bytes int64  `json:"bytes"`
}

func (s *Store) Save(src io.Reader, limit int64) (Object, error) {
	f, e := os.CreateTemp(filepath.Join(s.Root, "staging"), "lc-")
	if e != nil {
		return Object{}, e
	}
	defer os.Remove(f.Name())
	defer f.Close()
	sum, n, e := Hash(io.TeeReader(io.LimitReader(src, limit+1), f))
	if e != nil {
		return Object{}, e
	}
	if n > limit {
		return Object{}, Fail("SOURCE_SIZE", "File exceeds the permitted size.")
	}
	if f.Sync() != nil || f.Close() != nil {
		return Object{}, ErrStorage
	}
	o := Object{ID: ID(), SHA: sum, Bytes: n}
	p := s.Path(o)
	if os.Rename(f.Name(), p) != nil || syncDir(filepath.Dir(p)) != nil || syncDir(filepath.Dir(f.Name())) != nil {
		return Object{}, ErrStorage
	}
	x := s.Space()
	if x.Free < s.Limits.Reserve || x.Saved+x.Drafts+x.Disconnected > s.Limits.Saved {
		_ = os.Remove(p)
		return Object{}, ErrStorage
	}
	return o, nil
}
func (s *Store) SaveFile(path string, limit int64) (Object, error) {
	info, e := os.Lstat(path)
	if e != nil || !info.Mode().IsRegular() {
		return Object{}, ErrStorage
	}
	f, e := os.Open(path)
	if e != nil {
		return Object{}, e
	}
	defer f.Close()
	return s.Save(f, limit)
}
func Attach(tx *sql.Tx, record, role string, o Object) error {
	if o.ID == "" {
		return nil
	}
	if _, e := tx.Exec("INSERT INTO objects VALUES(?,?,?,?) ON CONFLICT(id) DO NOTHING", o.ID, o.SHA, o.Bytes, Now()); e != nil {
		return e
	}
	_, e := tx.Exec("INSERT INTO parts VALUES(?,?,?)", record, o.ID, role)
	return e
}
func Put(tx *sql.Tx, id, kind, dataset string, v any, expires int64, parents ...string) error {
	if _, e := tx.Exec("INSERT INTO records VALUES(?,?,?,?,?,?)", id, kind, dataset, Canon(v), Now(), expires); e != nil {
		return e
	}
	for _, parent := range parents {
		if parent == "" {
			continue
		}
		if _, e := tx.Exec("INSERT INTO parents VALUES(?,?)", id, parent); e != nil {
			return e
		}
	}
	return nil
}

type Query interface{ QueryRow(string, ...any) *sql.Row }

func Get(q Query, id, kind string, v any) error {
	var b []byte
	e := q.QueryRow("SELECT doc FROM records WHERE id=? AND kind=? AND (expires=0 OR expires>?)", id, kind, Now()).Scan(&b)
	if e == sql.ErrNoRows {
		return ErrInvisible
	}
	if e != nil || Decode(b, v) != nil {
		return fmt.Errorf("record: %w", ErrStorage)
	}
	return nil
}
func Update(tx *sql.Tx, id string, v any) error {
	r, e := tx.Exec("UPDATE records SET doc=? WHERE id=?", Canon(v), id)
	if e != nil {
		return e
	}
	n, e := r.RowsAffected()
	if e != nil || n != 1 {
		return ErrConflict
	}
	return nil
}
