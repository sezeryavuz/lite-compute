// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"database/sql"
	"strings"
	"sync"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Wait only for an outstanding request with exactly the same scoped
// key. An unrelated upload or preview cannot delay a cancellation.
type operationLocks struct {
	mu     sync.Mutex
	active map[string]chan struct{}
}

func (g *operationLocks) take(ctx context.Context, key string) (func(), bool) {
	for ctx.Err() == nil {
		g.mu.Lock()
		if g.active == nil {
			g.active = make(map[string]chan struct{})
		}
		ready, found := g.active[key]
		if !found {
			ready = make(chan struct{})
			g.active[key] = ready
			g.mu.Unlock()
			return func() {
				g.mu.Lock()
				delete(g.active, key)
				close(ready)
				g.mu.Unlock()
			}, true
		}
		g.mu.Unlock()
		select {
		case <-ctx.Done():
			return nil, false
		case <-ready:
		}
	}
	return nil, false
}

// Operations retain only opaque target IDs or terminal codes. Never persist
// response bodies, confirmations, credentials, URLs or request parameters.
func targetOf(a answer) string {
	switch x := a.body.(type) {
	case catalog.Job:
		return "job:" + x.ID
	case catalog.Draft:
		if x.Validation != nil {
			return "validation:" + x.ID + ":" + x.Validation.ID
		}
		return "draft:" + x.ID
	case catalog.Version:
		return "version:" + x.ID
	case catalog.Dataset:
		return "dataset:" + x.ID
	case export:
		return "export:" + x.ID
	case Map:
		if e, ok := x["error"].(*Fault); ok {
			return "error:" + e.Code
		}
		if x["reachable"] == true {
			return "test:reachable"
		}
	}
	return "status:"
}

func finishOperation(tx *sql.Tx, key string, status int, target string) error {
	if key == "" {
		return nil
	}
	result, e := tx.Exec("UPDATE operations SET status=?,target=? WHERE key=?", status, target, key)
	if e != nil {
		return e
	}
	if count, e := result.RowsAffected(); e != nil || count != 1 {
		return catalog.ErrConflict
	}
	return nil
}

func (s *Service) prior(c *call, status int, target string) answer {
	kind, id, found := strings.Cut(target, ":")
	if status == 0 {
		return fail(409, "UNCERTAIN", "Reconcile the earlier attempt locally. No new request was sent.")
	}
	if !found && status == 202 && len(target) == 26 {
		kind, id = "job", target
	}
	expired := fail(410, "ARTIFACT_EXPIRED", "The earlier result is no longer available. Review a new request.")
	c.w.Header().Set("Idempotency-Replayed", "true")
	switch kind {
	case "job":
		if !c.p.has("run:read") {
			return denied()
		}
		c.r.SetPathValue("id", id)
		c.r.Method = "GET"
		a := s.job(c)
		if a.status == 200 {
			a.status = status
			c.w.Header().Set("Location", "/api/v1/jobs/"+id)
		}
		return a
	case "dataset":
		d, e := catalog.Data(s.store.DB, id)
		if e != nil || !c.p.sees(id) {
			return hidden()
		}
		return answer{status, d}
	case "draft", "validation":
		var job string
		if kind == "validation" {
			id, job, _ = strings.Cut(id, ":")
		}
		var d catalog.Draft
		if !s.get(c, id, "draft", &d) {
			return expired
		}
		if kind == "validation" && (d.Validation == nil || d.Validation.ID != job) {
			return expired
		}
		c.w.Header().Set("Location", "/api/v1/drafts/"+id)
		return c.draftResponse(d, status)
	case "version":
		var v catalog.Version
		if !s.get(c, id, "version", &v) {
			return hidden()
		}
		return s.versionResponse(c, v, status)
	case "export":
		var x export
		if !s.get(c, id, "export", &x) {
			return expired
		}
		var r catalog.Run
		if !s.get(c, x.Run, "run", &r) {
			return hidden()
		}
		m, _, e := s.packageRun(c, r, x.Manifest.Mode, x.Manifest.Audience, len(x.Manifest.FileReceipts) > 0)
		if e != nil || Digest(m) != Digest(x.Manifest) {
			return denied()
		}
		return answer{status, x}
	case "error":
		return fail(status, id, "Previous operation failed. Review before starting a new attempt.")
	case "test":
		return ok(Map{"reachable": true, "credentialVerified": false, "previousStatus": status})
	}
	if strings.Contains(c.r.URL.Path, "/providers/zenodo/searches") || strings.Contains(c.r.URL.Path, "/records/") || strings.HasSuffix(c.r.URL.Path, "/preview") || strings.HasSuffix(c.r.URL.Path, "/previews") || strings.HasSuffix(c.r.URL.Path, "/clients") {
		return answer{410, Map{"error": Fail("ARTIFACT_EXPIRED", "The result was not retained. Review before starting a new request."), "previousStatus": status, "replayed": true}}
	}
	return ok(Map{"previousStatus": status, "replayed": true})
}

func (s *Service) beginOperation(c *call, path, intent, submission string) error {
	now := Now()
	write := func(tx *sql.Tx) error {
		// Only replace expired matching entries. Sweeping all expired keys
		// belongs to maintenance, not a user's retry or a capacity refusal.
		if _, e := tx.Exec("DELETE FROM operations WHERE key=? AND expires<=?", c.operation, now); e != nil {
			return e
		}
		// Reserve the terminal target's space even for a crash or rejection.
		// Pending markers hold no request data and cannot be read as results.
		if _, e := tx.Exec("INSERT INTO operations VALUES(?,?,0,?,?)", c.operation, intent, strings.Repeat(" ", 128), now+7*86400); e != nil {
			return e
		}
		if submission != "" {
			// Even a new key cannot resubmit a high-entropy credential submission ID.
			key := Sum([]byte("submission/" + submission))
			if _, e := tx.Exec("DELETE FROM operations WHERE key=? AND expires<=?", key, now); e != nil {
				return e
			}
			if _, e := tx.Exec("INSERT INTO operations VALUES(?,?,200,'status:',?)", key, intent, now+7*86400); e != nil {
				return catalog.ErrConflict
			}
		}
		return nil
	}
	switch {
	case c.r.Method == "DELETE", path == "/storage/cleanup", strings.HasSuffix(path, "/cancel"), strings.HasSuffix(path, "/revoke"), strings.HasSuffix(path, "/disconnect"):
		return s.store.Control(true, write)
	case path == "/runs/{id}/exports", path == "/runs/{id}/exports/preview":
		return s.store.Control(false, write)
	}
	hold, e := s.store.ReserveUpload(65536)
	if e != nil {
		return e
	}
	defer hold.Release()
	return hold.Publish(write)
}
