// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"database/sql"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Bind the entire operation to the earliest expiry, including a lookup
// table or a diagnostic upload. Permission checks at publication still
// apply if expiry races with completion. Called under the queue lock so
// a withdrawal cannot pass between validation and registration.
func (s *Service) lifetime(parent context.Context, p Principal, records ...string) (context.Context, context.CancelFunc) {
	until := p.Expires
	shorten := func(n int64) {
		if n > 0 && (until == 0 || n < until) {
			until = n
		}
	}
	invalid := func() (context.Context, context.CancelFunc) {
		ctx, cancel := context.WithCancel(parent)
		cancel()
		return ctx, cancel
	}
	if !s.auth.valid(p) || s.ctx.Err() != nil {
		return invalid()
	}
	for _, id := range records {
		if id == "" {
			continue
		}
		var expires int64
		if s.store.DB.QueryRow("SELECT expires FROM records WHERE id=?", id).Scan(&expires) != nil {
			return invalid()
		}
		shorten(expires)
		sources, e := All(s.store.DB, id)
		if e != nil {
			return invalid()
		}
		for _, d := range sources {
			if !p.sees(d.ID) || !p.permitted(d) {
				return invalid()
			}
			shorten(d.Rights.Expires)
		}
	}
	if until > 0 && until < 1<<34 {
		return context.WithDeadline(parent, time.Unix(until, 0))
	}
	return context.WithCancel(parent)
}

type liveRead struct {
	principal Principal
	records   []string
	dataset   string
	cancel    context.CancelFunc
}

// Track synchronous work and open downloads as well as queued jobs.
func (s *Service) watch(c *call, records ...string) (context.Context, func()) {
	return s.watchInput(c, "", records...)
}

// An incoming file has no record yet. Track its dataset under the queue
// lock so a withdrawal cannot miss a writer waiting for the next byte.
func (s *Service) watchInput(c *call, dataset string, records ...string) (context.Context, func()) {
	q := s.queue
	q.mu.Lock()
	ctx, cancel := s.lifetime(c.r.Context(), c.p, records...)
	if dataset != "" {
		d, e := Data(s.store.DB, dataset)
		if e != nil || !c.p.sees(dataset) || !c.p.permitted(d) {
			cancel()
		} else if d.Rights.Expires > 0 && d.Rights.Expires < 1<<34 {
			parent := cancel
			child, stop := context.WithDeadline(ctx, time.Unix(d.Rights.Expires, 0))
			ctx = child
			cancel = func() { stop(); parent() }
		}
	}
	end := context.AfterFunc(s.ctx, cancel)
	active := &liveRead{principal: c.p, records: records, dataset: dataset, cancel: cancel}
	q.reads[active] = true
	q.mu.Unlock()
	return ctx, func() {
		end()
		cancel()
		q.mu.Lock()
		delete(q.reads, active)
		q.mu.Unlock()
	}
}

func (s *Service) requestWork(c *call, ids []string, q Request, input, right string, receive func(Output, string) answer) answer {
	claim, e := s.store.ReserveWorker(0, q.Schema.Format)
	if e != nil {
		return problem(e)
	}
	defer claim.Release()
	return s.watchWork(c, ids, claim, q, input, right, receive)
}

func (s *Service) watchWork(c *call, ids []string, claim *Reservation, q Request, input, right string, receive func(Output, string) answer) answer {
	ctx, done := s.watch(c, ids...)
	defer done()
	if ctx.Err() != nil {
		return hidden()
	}
	result := s.work(ctx, claim, q, input, right, receive)
	if ctx.Err() != nil || !s.auth.valid(c.p) {
		return hidden()
	}
	return result
}

// Retire a request while it still waits for a slot. Do not run a
// computation or retain a disk reservation after the grant ends.
func (q *queue) prune() {
	for i := len(q.pending) - 1; i >= 0; i-- {
		t := q.pending[i]
		if t.ctx.Err() == nil {
			continue
		}
		err := q.s.store.Tx(func(tx *sql.Tx) error {
			reason := Fail("INTERRUPTED", "Access expired or execution stopped.")
			if t.draft != nil {
				d, e := currentValidation(tx, *t.draft)
				if e != nil {
					return e
				}
				v := d.Validation
				if v.State != "queued" {
					return ErrConflict
				}
				v.State, v.Progress, v.Error = "failed", 100, reason
				return Update(tx, d.ID, d)
			}
			var j Job
			if e := Get(tx, t.id(), "job", &j); e != nil {
				return e
			}
			if j.State != "queued" {
				return ErrConflict
			}
			j.State, j.Progress, j.Error = "failed", 100, reason
			return Update(tx, j.ID, j)
		})
		q.checkTransition(err)
		q.remove(i, false)
		t.cancel()
		t.claim.Release()
	}
}
