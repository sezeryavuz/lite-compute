// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"database/sql"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func validRights(r Rights) bool {
	for _, value := range []string{r.Creator, r.Citation, r.Version, r.Source, r.License, r.Basis, r.Audience} {
		if strings.TrimSpace(value) == "" {
			return false
		}
	}
	date, e := time.Parse(time.DateOnly, r.Retrieved)
	const lastSecond = 253402300799 // 9999-12-31T23:59:59Z
	return e == nil && date.Year() > 0 && r.Process && r.Retain && r.Confirmed &&
		(r.Expires == 0 || r.Expires > Now() && r.Expires <= lastSecond)
}
func (s *Service) datasets(c *call) answer {
	db := s.store.DB
	if c.r.Method == "POST" {
		var in struct {
			Title       string   `json:"title"`
			Description string   `json:"description"`
			Tags        []string `json:"tags"`
			Rights      Rights   `json:"rights"`
		}
		if len(c.body) > 16384 || !c.decode(&in) || strings.TrimSpace(in.Title) == "" || len(in.Title) > 256 {
			return invalid()
		}
		d := Dataset{Title: in.Title, Description: in.Description, Tags: in.Tags, Rights: in.Rights}
		if !validRights(d.Rights) {
			return fail(422, "RIGHTS", "Confirm current rights, provenance, processing and retention.")
		}
		hold, e := s.store.ReserveUpload(65536)
		if e != nil {
			return problem(e)
		}
		defer hold.Release()
		d.ID = ID()
		d.Created = Now()
		if !c.p.permitted(d) {
			return denied()
		}
		e = hold.Publish(func(tx *sql.Tx) error {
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
			s.auth.undoExtend(c.p, d.ID)
			return problem(e)
		}
		return created(d)
	}
	offset, limit, yes := c.page()
	if !yes {
		return invalid()
	}
	query, parseErr := url.ParseQuery(c.r.URL.RawQuery)
	f, valid := s.searchSpec(query)
	if parseErr != nil || !valid {
		return invalid()
	}
	items := []Dataset{}
	var searchErr error
	err := s.recent("", "", func(id string) bool {
		if !c.p.sees(id) {
			return true
		}
		d, e := Data(db, id)
		if e != nil || !c.p.Owner && !d.Rights.Metadata || !f.permitted(d) {
			return true
		}
		matched, e := s.matches(c, d, f)
		if e != nil {
			searchErr = e
			return false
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
	if err != nil || searchErr != nil {
		return storage()
	}
	return ok(Map{"items": items})
}
func (s *Service) upload(c *call) answer {
	d, e := Data(s.store.DB, c.id())
	if e != nil || !c.p.sees(d.ID) || !c.p.permitted(d) {
		return hidden()
	}
	parent := c.r.Header.Get("X-Parent-Version")
	if parent != "" {
		var v Version
		if !s.get(c, parent, "version", &v) || v.Dataset != d.ID || v.Raw.ID == "" {
			return hidden()
		}
	}
	n := c.r.ContentLength
	if n < 1 || n > s.store.Limits.Source {
		return fail(413, "SOURCE_SIZE", "Supply an explicit file size within the profile limit.")
	}
	hold, e := s.store.ReserveUpload(n + 65536)
	if e != nil {
		return problem(e)
	}
	defer hold.Release()
	ctx, done := s.watchInput(c, d.ID)
	defer done()
	if ctx.Err() != nil {
		return hidden()
	}
	controller := http.NewResponseController(c.w)
	interrupted := make(chan struct{})
	stop := context.AfterFunc(ctx, func() {
		defer close(interrupted)
		_ = controller.SetReadDeadline(time.Now())
	})
	raw, e := hold.Save(c.r.Body, n)
	if !stop() {
		<-interrupted
	}
	if ctx.Err() != nil {
		if e == nil {
			os.Remove(s.store.Path(raw))
		}
		return hidden()
	}
	if e != nil {
		return problem(e)
	}
	if raw.SHA != c.r.Header.Get("X-Content-SHA256") || raw.Bytes != n {
		os.Remove(s.store.Path(raw))
		return fail(422, "CHECKSUM", "Source digest or length differs.")
	}
	return s.attachUpload(c, hold, d, raw, nil, 201, parent)
}
func (s *Service) attachUpload(c *call, hold *Reservation, d Dataset, raw Object, origin Map, status int, parent string) answer {
	a := s.newDraft(c, hold, d, raw, origin, status, parent)
	if a.status >= 400 {
		// A commit error can have an ambiguous outcome. Only discard the
		// newly generated object if no committed pointer references it.
		var count int
		if s.store.DB.QueryRow("SELECT count(*) FROM parts WHERE object=?", raw.ID).Scan(&count) == nil && count == 0 {
			os.Remove(s.store.Path(raw))
		}
	}
	return a
}

func (s *Service) newDraft(c *call, hold *Reservation, d Dataset, raw Object, origin Map, status int, parent string) answer {
	u := Draft{Parent: parent, ID: ID(), Dataset: d.ID, Raw: raw, Origin: origin}
	e := hold.Publish(func(tx *sql.Tx) error {
		if !s.auth.valid(c.p) || c.r.Context().Err() != nil {
			return ErrInvisible
		}
		if _, e := Data(tx, d.ID); e != nil {
			return e
		}
		if parent != "" {
			var v Version
			if Get(tx, parent, "version", &v) != nil || v.Dataset != d.ID || v.Raw.ID == "" {
				return ErrInvisible
			}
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
	return c.draftResponse(u, status)
}

// A row grant lets a client inspect measurements. Provider identifiers,
// file names and acquisition receipts require catalogue access as well.
// Project copies only. The stored evidence must survive client edits.
func (p Principal) visibleDraft(d Draft) Draft {
	if !p.has("catalog:read") {
		d.Origin = nil
	}
	return d
}

func (p Principal) visibleVersion(v Version) Version {
	if !p.has("catalog:read") {
		v.Origin = nil
	}
	return v
}

func (c *call) draftResponse(d Draft, status int) answer {
	d = c.p.visibleDraft(d)
	c.tag(Digest(d))
	return answer{status, d}
}

func (s *Service) draft(c *call) answer {
	var u Draft
	if !s.get(c, c.id(), "draft", &u) {
		return hidden()
	}
	if c.r.Method == "GET" {
		return c.draftResponse(u, 200)
	}
	var schema Schema
	if !c.decode(&schema) || !KnownReader(schema.Format) || len(schema.Columns) == 0 {
		return invalid()
	}
	if width, limit := len(schema.Columns), s.store.Limits.Columns; width > limit {
		return fail(422, "WIDTH", fmt.Sprintf("The schema declares %d columns. This library allows %d. Review the source and the active profile.", width, limit))
	}
	if f := s.engine.CheckReader(schema.Format); f != nil {
		return problem(f)
	}
	if u.Raw.Bytes > s.store.Limits.Source {
		return problem(Fail("SOURCE_SIZE", "Check the current byte limit before validating this draft."))
	}
	if u.Validation.Active() {
		return fail(409, "VALIDATION_ACTIVE", "Cancel the active validation or wait for it to finish.")
	}
	switch c.r.Header.Get("Prefer") {
	case "respond-async":
		return s.startValidation(c, u, schema)
	case "":
	default:
		return invalid()
	}
	if !s.queue.acquire(schema.Format, u.Dataset) {
		return busy()
	}
	defer s.queue.release(schema.Format, u.Dataset)
	projected := s.validationBytes(u, schema)
	hold, e := s.store.ReserveWorker(projected+reviewMetadata, schema.Format)
	if e != nil {
		return problem(e)
	}
	defer hold.Release()
	// Revoke the previous review even when the replacement fails validation.
	before := Digest(u)
	u.Table = nil
	u.Material = Object{}
	u.Validation = nil
	save := func() error {
		return hold.Publish(func(tx *sql.Tx) error {
			if _, e := Data(tx, u.Dataset); e != nil {
				return e
			}
			if !s.auth.valid(c.p) || c.r.Context().Err() != nil {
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
			u.Reviewed = Now()
			if _, e := tx.Exec("UPDATE records SET expires=? WHERE id=?", u.Reviewed+int64(s.store.Limits.DraftHours)*3600, u.ID); e != nil {
				return e
			}
			return Update(tx, u.ID, u)
		})
	}
	if e := save(); e != nil {
		return problem(e)
	}
	before = Digest(u)
	ctx, done := s.watch(c, u.ID)
	defer done()
	if ctx.Err() != nil {
		return hidden()
	}
	result := s.checkDraft(ctx, u, schema, projected, hold)
	if ctx.Err() != nil {
		return hidden()
	}
	if result.status != 200 {
		return result
	}
	u = result.body.(Draft)
	if e := save(); e != nil {
		return problem(e)
	}
	return c.draftResponse(u, 200)
}
func (s *Service) versions(c *call) answer {
	id := c.id()
	db := s.store.DB
	if _, e := Data(db, id); e != nil || !c.p.sees(id) {
		return hidden()
	}
	if c.r.Method == "GET" {
		return s.versionPage(c, id)
	}
	var x struct {
		Draft  string `json:"draft"`
		Parent string `json:"parent"`
		Note   string `json:"note"`
	}
	if !c.decode(&x) || len(x.Note) > 4096 {
		return invalid()
	}
	hold, e := s.store.ReserveUpload(reviewMetadata)
	if e != nil {
		return problem(e)
	}
	defer hold.Release()
	var v Version
	e = hold.Publish(func(tx *sql.Tx) error {
		if !s.auth.valid(c.p) {
			return ErrInvisible
		}
		var u Draft
		if Get(tx, x.Draft, "draft", &u) != nil || u.Dataset != id {
			return ErrInvisible
		}
		if (u.Parent != "" && u.Parent != x.Parent) || u.Table == nil || u.Validation != nil && u.Validation.State != "succeeded" || !c.match(Digest(c.p.visibleDraft(u))) {
			return ErrConflict
		}
		if x.Parent != "" {
			var p Version
			if Get(tx, x.Parent, "version", &p) != nil || p.Dataset != id || p.Raw.ID == "" {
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
	return created(c.p.visibleVersion(v))
}
func (s *Service) freeze(tx *sql.Tx, v Version) error {
	if f := s.engine.CheckReader(v.Table.Schema.Format); f != nil {
		return f
	}
	if f := v.CheckLimits(s.store.Limits); f != nil {
		return f
	}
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
	if e := Attach(tx, v.ID, "membership", v.Membership); e != nil {
		return e
	}
	return Attach(tx, v.ID, "material", v.Material)
}
func (s *Service) version(c *call) answer {
	var v Version
	if !s.get(c, c.id(), "version", &v) {
		return hidden()
	}
	return s.versionResponse(c, v, 200)
}
func (s *Service) versionResponse(c *call, v Version, status int) answer {
	v = c.p.visibleVersion(v)
	var body any = v
	if len(v.Inputs) > 0 {
		if hold, err := s.reviewPreparation(c.p, v.ID); err != nil {
			return problem(err)
		} else if hold.fault() != nil {
			body = heldVersion{v, hold}
		}
	}
	c.tag(Digest(body))
	return answer{status, body}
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
