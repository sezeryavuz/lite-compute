// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"database/sql"
	"errors"
	"path/filepath"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Allow for the 4 MiB worker reply, the request and catalogue framing.
const reviewMetadata = 6 * MiB

func (s *Service) validationBytes(d Draft, schema Schema) int64 {
	projected := int64(2 * MiB)
	if schema.Format != "csv@1.0.0" {
		projected += min(s.store.Limits.Expanded, s.store.Limits.Scratch, 3*d.Raw.Bytes)
	}
	return projected
}

// Synchronous and queued validation read the same immutable bytes in the
// same confined worker. Material becomes visible only with the full table.
func (s *Service) checkDraft(ctx context.Context, d Draft, schema Schema, projected int64, hold *Reservation) answer {
	finish := s.store.BeginSourceRead(d.Raw)
	if finish == nil {
		return storage()
	}
	defer finish()
	return s.work(ctx, hold, Request{Action: "validate", Schema: schema}, s.store.Path(d.Raw), "", func(o Output, dir string) answer {
		d.Table = o.Table
		if schema.Format != "csv@1.0.0" {
			obj, e := hold.SaveFile(filepath.Join(dir, "table.parquet"), projected)
			if e != nil {
				return problem(e)
			}
			d.Material = obj
		}
		return ok(d)
	})
}

func (s *Service) startValidation(c *call, d Draft, schema Schema) answer {
	before := Digest(d)
	d.Table = nil
	d.Material = Object{}
	d.Reviewed = 0
	d.Validation = &Validation{ID: ID(), State: "queued", Schema: schema, Created: Now(), OwnerSubmitted: c.p.Owner}
	if err := s.queue.addValidation(d, c.p, before, c.operation); err != nil {
		if errors.Is(err, queueFull) {
			return busy()
		}
		return problem(err)
	}
	c.w.Header().Set("Preference-Applied", "respond-async")
	c.w.Header().Set("Location", "/api/v1/drafts/"+d.ID)
	return c.draftResponse(d, 202)
}

var queueFull = errors.New("no pending slot")

func (q *queue) addValidation(d Draft, p Principal, before, operation string) error {
	q.mu.Lock()
	defer q.mu.Unlock()
	s := q.s
	st := s.store
	if f := s.engine.CheckReader(d.Validation.Schema.Format); f != nil {
		return f
	}
	// A queued review may survive a change in operator policy.
	if d.Raw.Bytes > st.Limits.Source || len(d.Validation.Schema.Columns) == 0 || len(d.Validation.Schema.Columns) > st.Limits.Columns {
		return Fail("LIMIT", "Review this draft against the current limits.")
	}
	if !q.room(d.Validation.Schema.Format, d.Dataset) {
		return queueFull
	}
	if !s.auth.valid(p) || !s.allowed(p, d.ID) {
		return ErrInvisible
	}
	n := s.validationBytes(d, d.Validation.Schema)
	hold, e := st.ReserveWorker(n+reviewMetadata, d.Validation.Schema.Format)
	if e != nil {
		return e
	}
	if operation != "" {
		e = hold.Publish(func(tx *sql.Tx) error {
			var current Draft
			if !s.auth.valid(p) || Get(tx, d.ID, "draft", &current) != nil {
				return ErrInvisible
			}
			if _, e := Data(tx, d.Dataset); e != nil {
				return e
			}
			if current.Validation.Active() || Digest(current) != before {
				return ErrConflict
			}
			if _, e := tx.Exec("DELETE FROM parts WHERE record=? AND role='material'", d.ID); e != nil {
				return e
			}
			if _, e := tx.Exec("UPDATE records SET expires=? WHERE id=?", d.Validation.Created+int64(st.Limits.DraftHours)*3600, d.ID); e != nil {
				return e
			}
			if e := Update(tx, d.ID, d); e != nil {
				return e
			}
			return finishOperation(tx, operation, 202, "validation:"+d.ID+":"+d.Validation.ID)
		})
		if e != nil {
			hold.Release()
			return e
		}
	}
	ctx, cancel := s.lifetime(s.ctx, p, d.ID)
	q.offer(&task{draft: &d, principal: p, ctx: ctx, cancel: cancel, claim: hold})
	q.start()
	return nil
}

// Always read the current state in the transaction. Cancellation and the
// terminal transition race at this point. A replaced review cannot publish.
func currentValidation(tx *sql.Tx, previous Draft) (Draft, error) {
	var d Draft
	if err := Get(tx, previous.ID, "draft", &d); err != nil {
		return d, err
	}
	if d.Validation == nil || d.Validation.ID != previous.Validation.ID || d.Raw != previous.Raw ||
		d.Dataset != previous.Dataset || Digest(d.Validation.Schema) != Digest(previous.Validation.Schema) {
		return d, ErrConflict
	}
	return d, nil
}

func (q *queue) validate(t *task) {
	begin := time.Now()
	s := q.s
	d := *t.draft
	a := fail(503, "INTERRUPTED", "Validation interrupted. Review the draft before trying again.")
	defer func() {
		_ = recover()
		var done Validation
		record := func(tx *sql.Tx) error {
			current, e := currentValidation(tx, d)
			if e != nil {
				return e
			}
			v := current.Validation
			if !v.Active() {
				return nil
			}
			v.Progress = 100
			_, source := Data(tx, current.Dataset)
			switch {
			case v.State == "cancelling":
				v.State = "cancelled"
			case t.ctx.Err() != nil || source != nil || !s.auth.valid(t.principal):
				v.State = "failed"
				v.Error = Fail("INTERRUPTED", "Validation stopped or access expired.")
			case a.status != 200:
				v.State = "failed"
				response, _ := a.body.(Map)
				v.Error, _ = response["error"].(*Fault)
				if v.Error == nil {
					v.Error = Fail("INTERRUPTED", "Validation did not finish.")
				}
			default:
				checked := a.body.(Draft)
				current.Material = checked.Material
				current.Table = checked.Table
				if e := Attach(tx, current.ID, "material", current.Material); e != nil {
					return e
				}
				v.State = "succeeded"
			}
			done = *v
			return Update(tx, current.ID, current)
		}
		var err error
		if a.status == 200 {
			err = t.claim.Publish(record)
			var capacity *Fault
			if errors.As(err, &capacity) {
				a = problem(capacity)
				err = s.store.Tx(record)
			}
		} else {
			err = s.store.Tx(record)
		}
		q.checkTransition(err)
		s.finished(validationJob, done.State, done.Error, err, begin)
	}()
	e := s.store.Tx(func(tx *sql.Tx) error {
		current, e := currentValidation(tx, d)
		if e != nil {
			return e
		}
		if current.Validation.State != "queued" || !s.auth.valid(t.principal) {
			return ErrConflict
		}
		if _, e := Data(tx, current.Dataset); e != nil {
			return e
		}
		current.Validation.State = "running"
		current.Validation.Progress = 10
		return Update(tx, current.ID, current)
	})
	if e != nil || !s.allowed(t.principal, d.ID) {
		return
	}
	a = s.checkDraft(t.ctx, d, d.Validation.Schema, s.validationBytes(d, d.Validation.Schema), t.claim)
}

func (s *Service) cancelValidation(c *call) answer {
	var x struct {
		Validation string `json:"validation"`
	}
	if !c.decode(&x) || x.Validation == "" {
		return invalid()
	}
	var d Draft
	if !s.get(c, c.id(), "draft", &d) {
		return hidden()
	}
	q := s.queue
	q.mu.Lock()
	defer q.mu.Unlock()
	e := s.store.Tx(func(tx *sql.Tx) error {
		if !s.auth.valid(c.p) || Get(tx, c.id(), "draft", &d) != nil {
			return ErrInvisible
		}
		if _, e := Data(tx, d.Dataset); e != nil {
			return e
		}
		v := d.Validation
		if v == nil || v.ID != x.Validation {
			return ErrConflict
		}
		switch v.State {
		case "queued":
			v.State = "cancelled"
			v.Progress = 100
		case "running":
			v.State = "cancelling"
		default:
			return nil
		}
		return Update(tx, d.ID, d)
	})
	if e != nil {
		return problem(e)
	}
	q.cancelLocked(x.Validation)
	return c.draftResponse(d, 200)
}

// Only a still-authorized local queued review may restart. A partly run
// validation never approves a schema or reconstructs a lost acknowledgement.
func (s *Service) recoverValidations() error {
	rows, e := s.store.DB.Query(`SELECT doc FROM records WHERE kind='draft' AND expires>? AND json_extract(CAST(doc AS TEXT),'$.validation.state') IN ('running','queued','cancelling') ORDER BY rowid`, Now())
	if e != nil {
		return e
	}
	var interrupted []Draft
	for rows.Next() {
		var b []byte
		var d Draft
		if rows.Scan(&b) != nil || Decode(b, &d) != nil || !d.Validation.Active() {
			rows.Close()
			return ErrStorage
		}
		interrupted = append(interrupted, d)
	}
	if e = rows.Err(); e != nil {
		rows.Close()
		return e
	}
	rows.Close()
	for _, d := range interrupted {
		v := d.Validation
		if v.State == "queued" && v.OwnerSubmitted && s.queue.addValidation(d, Principal{Owner: true, ID: "recovery"}, "", "") == nil {
			continue
		}
		if v.State == "cancelling" {
			v.State = "cancelled"
		} else {
			v.State = "failed"
			v.Error = Fail("INTERRUPTED", "Validation interrupted during restart.")
		}
		v.Progress = 100
		if e := s.store.Tx(func(tx *sql.Tx) error { return Update(tx, d.ID, d) }); e != nil {
			return e
		}
	}
	return nil
}

// The library shows only review metadata. Never include samples, proposed
// schemas or validation faults in a list of unconfirmed uploads.
func (s *Service) draftPage(c *call) answer {
	offset, limit, okPage := c.page()
	if !okPage {
		return invalid()
	}
	db := s.store.DB
	d, err := Data(db, c.id())
	if err != nil || !c.p.sees(d.ID) || !c.p.permitted(d) {
		return hidden()
	}
	items := []Map{}
	var failure error
	err = s.recent("draft", d.ID, func(id string) bool {
		var u Draft
		if !s.get(c, id, "draft", &u) {
			return true
		}
		if offset > 0 {
			offset--
			return true
		}
		var created, expires int64
		e := db.QueryRow("SELECT created,expires FROM records WHERE id=? AND kind='draft' AND expires>?", id, Now()).Scan(&created, &expires)
		if e == sql.ErrNoRows {
			return true
		}
		if e != nil {
			failure = e
			return false
		}
		x := Map{"id": id, "state": "uploaded", "bytes": u.Raw.Bytes, "sha256": u.Raw.SHA, "created": created, "expires": expires}
		if u.Parent != "" {
			x["parent"] = u.Parent
		}
		if v := u.Validation; v != nil {
			x["validation"] = v.ID
			x["state"] = v.State
			x["format"] = v.Schema.Format
		} else if u.Table != nil {
			x["state"] = "succeeded"
			x["format"] = u.Table.Schema.Format
		}
		items = append(items, x)
		return len(items) < limit
	})
	if err != nil || failure != nil {
		return storage()
	}
	if !s.auth.valid(c.p) {
		return denied()
	}
	if _, e := Data(db, d.ID); e != nil {
		return hidden()
	}
	return ok(Map{"items": items})
}
