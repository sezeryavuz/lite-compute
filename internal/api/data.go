// SPDX-License-Identifier: Apache-2.0
package api

import (
	"database/sql"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func validRights(r Rights) bool {
	_, e := time.Parse(time.DateOnly, r.Retrieved)
	return e == nil && r.Creator != "" && r.Citation != "" && r.Version != "" && r.Source != "" && r.License != "" && r.Basis != "" && r.Audience != "" &&
		r.Process && r.Retain && r.Confirmed && (r.Expires == 0 || r.Expires > Now())
}
func (s *Service) datasets(c *call) answer {
	db := s.store.DB
	if c.r.Method == "POST" {
		var d Dataset
		if !c.decode(&d) || d.ID != "" || d.Created != 0 || strings.TrimSpace(d.Title) == "" || len(d.Title) > 256 || len(c.body) > 16384 {
			return invalid()
		}
		if !validRights(d.Rights) {
			return fail(422, "RIGHTS", "Confirm current rights, provenance, processing and retention.")
		}
		release, e := s.store.Reserve(65536, 0)
		if e != nil {
			return problem(e)
		}
		defer release()
		d.ID = ID()
		d.Created = Now()
		if !c.p.permitted(d) {
			return denied()
		}
		e = s.store.Tx(func(tx *sql.Tx) error {
			if _, e := tx.Exec("INSERT INTO datasets(id,doc,created,expires) VALUES(?,?,?,?)", d.ID, Canon(d), d.Created, d.Rights.Expires); e != nil {
				return e
			}
			if err := finishOperation(tx, c.operation, 201, "dataset:"+d.ID); err != nil {
				return err
			}
			if !s.auth.extend(c.p, d.ID) {
				return ErrInvisible
			}
			return nil
		})
		if e != nil {
			return problem(e)
		}
		return created(d)
	}
	offset, limit, yes := c.page()
	if !yes {
		return invalid()
	}
	q := c.r.URL.Query()
	var items []Dataset
	err := s.recent("", "", func(id string) bool {
		d, err := Data(db, id)
		if err != nil || !c.p.sees(d.ID) || !c.p.Owner && !d.Rights.Metadata || q.Has("tag") && !slices.Contains(d.Tags, q.Get("tag")) || q.Get("rights") == "originals" && !d.Rights.Originals {
			return true
		}
		needle := strings.ToLower(q.Get("q"))
		summary := strings.Contains(strings.ToLower(string(Canon(d))), needle)
		matched := summary && q.Get("format") == ""
		if !matched && c.p.has("data:read") {
			_ = s.recent("version", id, func(key string) bool {
				var v Version
				if !s.get(c, key, "version", &v) {
					return true
				}
				if format := q.Get("format"); format != "" && format != v.Table.Schema.Format {
					return true
				}
				matched = summary || strings.Contains(strings.ToLower(v.Note+" "+string(Canon(v.Table.Schema))), needle)
				return !matched
			})
		}
		if !matched {
			return true
		}
		if offset > 0 {
			offset--
			return true
		}
		items = append(items, d)
		return len(items) < limit
	})
	if err != nil {
		return storage()
	}
	return ok(Map{"items": items})
}
func (s *Service) upload(c *call) answer {
	d, e := Data(s.store.DB, c.id())
	if e != nil || !c.p.sees(d.ID) || !c.p.permitted(d) {
		return hidden()
	}
	n := c.r.ContentLength
	if n < 1 || n > s.store.Limits.Source {
		return fail(413, "SOURCE_SIZE", "Supply an explicit file size within the profile limit.")
	}
	release, e := s.store.Reserve(n+65536, n)
	if e != nil {
		return problem(e)
	}
	defer release()
	raw, e := s.store.Save(c.r.Body, n)
	if e != nil {
		return problem(e)
	}
	if raw.SHA != c.r.Header.Get("X-Content-SHA256") || raw.Bytes != n {
		os.Remove(s.store.Path(raw))
		return fail(422, "CHECKSUM", "Source digest or length differs.")
	}
	return s.newDraft(c, d, raw, nil, 201)
}
func (s *Service) newDraft(c *call, d Dataset, raw Object, origin Map, status int) answer {
	u := Draft{ID: ID(), Dataset: d.ID, Raw: raw, Origin: origin}
	e := s.store.Tx(func(tx *sql.Tx) error {
		if !s.auth.valid(c.p) {
			return ErrInvisible
		}
		if _, e := Data(tx, d.ID); e != nil {
			return e
		}
		if e := Put(tx, u.ID, "draft", d.ID, u, Now()+int64(s.store.Limits.DraftHours)*3600); e != nil {
			return e
		}
		if e := Attach(tx, u.ID, "raw", raw); e != nil {
			return e
		}
		return finishOperation(tx, c.operation, status, "draft:"+u.ID)
	})
	if e != nil {
		return problem(e)
	}
	c.w.Header().Set("Location", "/api/v1/drafts/"+u.ID)
	c.tag(Digest(u))
	return answer{status, u}
}
func (s *Service) draft(c *call) answer {
	var u Draft
	if !s.get(c, c.id(), "draft", &u) {
		return hidden()
	}
	if c.r.Method == "GET" {
		c.tag(Digest(u))
		return ok(u)
	}
	var schema Schema
	if !c.decode(&schema) || len(schema.Columns) > s.store.Limits.Columns {
		return invalid()
	}
	if !s.queue.acquire(schema.Format) {
		return busy()
	}
	defer s.queue.release(schema.Format)
	if !s.store.Valid(u.Raw) {
		return storage()
	}
	// Revoke the previous review even when the replacement fails validation.
	before := Digest(u)
	u.Table = nil
	u.Material = Object{}
	save := func() error {
		return s.store.Tx(func(tx *sql.Tx) error {
			if _, e := Data(tx, u.Dataset); e != nil {
				return e
			}
			if !s.auth.valid(c.p) {
				return ErrInvisible
			}
			var current Draft
			if Get(tx, u.ID, "draft", &current) != nil || Digest(current) != before {
				return ErrConflict
			}
			if _, e := tx.Exec("DELETE FROM parts WHERE record=? AND role='material'", u.ID); e != nil {
				return e
			}
			if e := Attach(tx, u.ID, "material", u.Material); e != nil {
				return e
			}
			if _, e := tx.Exec("UPDATE records SET expires=? WHERE id=?", Now()+int64(s.store.Limits.DraftHours)*3600, u.ID); e != nil {
				return e
			}
			return Update(tx, u.ID, u)
		})
	}
	if e := save(); e != nil {
		return problem(e)
	}
	before = Digest(u)
	projected := int64(2 * MiB)
	if schema.Format != "csv@1.0.0" {
		projected += min(s.store.Limits.Expanded, s.store.Limits.Scratch, 3*u.Raw.Bytes)
	}
	release, e := s.store.Reserve(projected, projected)
	if e != nil {
		return problem(e)
	}
	defer release()
	return s.work(c.r.Context(), Request{Action: "validate", Schema: schema}, s.store.Path(u.Raw), "", func(o Output, dir string) answer {
		u.Table = o.Table
		if schema.Format != "csv@1.0.0" {
			obj, e := s.store.SaveFile(filepath.Join(dir, "table.parquet"), projected)
			if e != nil {
				return problem(e)
			}
			u.Material = obj
		}
		if e := save(); e != nil {
			return problem(e)
		}
		c.tag(Digest(u))
		return ok(u)
	})
}
func (s *Service) versions(c *call) answer {
	id := c.id()
	db := s.store.DB
	if _, e := Data(db, id); e != nil || !c.p.sees(id) {
		return hidden()
	}
	if c.r.Method == "GET" {
		off, n, yes := c.page()
		if !yes {
			return invalid()
		}
		rows, e := db.Query("SELECT id FROM records WHERE dataset=? AND kind='version' ORDER BY rowid DESC", id)
		if e != nil {
			return storage()
		}
		var ids []string
		for rows.Next() {
			var v string
			if rows.Scan(&v) != nil {
				rows.Close()
				return storage()
			}
			ids = append(ids, v)
		}
		rows.Close()
		var list []Version
		for _, vid := range ids {
			var v Version
			if !s.get(c, vid, "version", &v) {
				continue
			}
			if off > 0 {
				off--
				continue
			}
			list = append(list, v)
			if len(list) == n {
				break
			}
		}
		return ok(Map{"items": list})
	}
	var x struct {
		Draft  string `json:"draft"`
		Parent string `json:"parent"`
		Note   string `json:"note"`
	}
	if !c.decode(&x) || len(x.Note) > 4096 {
		return invalid()
	}
	release, e := s.store.Reserve(MiB, 0)
	if e != nil {
		return problem(e)
	}
	defer release()
	var v Version
	e = s.store.Tx(func(tx *sql.Tx) error {
		if !s.auth.valid(c.p) {
			return ErrInvisible
		}
		var u Draft
		if Get(tx, x.Draft, "draft", &u) != nil || u.Dataset != id {
			return ErrInvisible
		}
		if u.Table == nil || !c.match(Digest(u)) {
			return ErrConflict
		}
		if x.Parent != "" {
			var p Version
			if Get(tx, x.Parent, "version", &p) != nil || p.Dataset != id {
				return ErrInvisible
			}
		}
		v = Version{ID: ID(), Dataset: id, Parent: x.Parent, Note: x.Note, Created: Now(), Table: *u.Table, Raw: u.Raw, Material: u.Material, Origin: u.Origin}
		if e := s.freeze(tx, v); e != nil {
			return e
		}
		if _, e := tx.Exec("DELETE FROM records WHERE id=?", u.ID); e != nil {
			return e
		}
		return finishOperation(tx, c.operation, 201, "version:"+v.ID)
	})
	if e != nil {
		return problem(e)
	}
	return created(v)
}
func (s *Service) freeze(tx *sql.Tx, v Version) error {
	var count int
	if tx.QueryRow("SELECT count(*) FROM records WHERE kind='version'").Scan(&count) != nil {
		return ErrStorage
	}
	if count >= s.store.Limits.Versions {
		return Fail("SAVED_LIMIT", "Version capacity reached.")
	}
	if _, e := Data(tx, v.Dataset); e != nil {
		return e
	}
	for _, id := range v.Inputs {
		if _, e := All(tx, id); e != nil {
			return e
		}
	}
	if e := Put(tx, v.ID, "version", v.Dataset, v, 0, v.Inputs...); e != nil {
		return e
	}
	if e := Attach(tx, v.ID, "raw", v.Raw); e != nil {
		return e
	}
	return Attach(tx, v.ID, "material", v.Material)
}
func (s *Service) version(c *call) answer {
	var v Version
	if !s.get(c, c.id(), "version", &v) {
		return hidden()
	}
	c.tag(Digest(v))
	return ok(v)
}
func (s *Service) revoke(c *call) answer {
	id := c.id()
	e := s.store.Tx(func(tx *sql.Tx) error {
		if _, e := Data(tx, id); e != nil {
			return e
		}
		if _, e := tx.Exec("UPDATE datasets SET revoked=1 WHERE id=?", id); e != nil {
			return e
		}
		_, e := tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "revoked", Now(), id)
		return e
	})
	if e != nil {
		return problem(e)
	}
	s.queue.recheck()
	return ok(Map{"revoked": true})
}
