// SPDX-License-Identifier: Apache-2.0
package api

import (
	"database/sql"
	"net/http"
	"strings"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func (s *Service) storageRoutes() {
	s.route("GET /storage", "owner", s.capacity)
	s.route("POST /storage/cleanup/preview", "owner", s.sweep)
	s.route("POST /storage/cleanup", "owner", s.sweep)
	s.route("GET /datasets/{id}/deletion-preview", "owner", s.removal)
	s.route("DELETE /datasets/{id}", "owner", s.removal)
}
func (s *Service) capacity(c *call) answer {
	q := s.queue
	q.mu.Lock()
	counts := Map{"active": len(q.active), "slotsUsed": q.slots, "queued": len(q.pending)}
	q.mu.Unlock()
	x := s.store.Space()
	var lastBackup, lastRestore, failed, replays, methods int64
	db := s.store.DB
	if db.QueryRow("SELECT coalesce(max(time) FILTER(WHERE kind='backup'),0),coalesce(max(time) FILTER(WHERE kind='restore'),0) FROM events").Scan(&lastBackup, &lastRestore) != nil {
		return storage()
	}
	if db.QueryRow(`SELECT
        count(*) FILTER(WHERE kind='job' AND json_extract(CAST(doc AS TEXT),'$.state')='failed'),
        count(*) FILTER(WHERE kind='run' AND json_extract(CAST(doc AS TEXT),'$.verification.state')='different'),
        count(*) FILTER(WHERE kind='run' AND EXISTS(
            SELECT 1 FROM json_each(CAST(doc AS TEXT),'$.verification.differences') WHERE value='method'))
        FROM records WHERE kind IN ('job','run')`).Scan(&failed, &replays, &methods) != nil {
		return storage()
	}
	latest, e := s.store.LastRecovery()
	if e != nil {
		return storage()
	}
	now := Now()
	var restoreAge *int64
	if lastRestore > 0 && lastRestore <= now {
		seconds := now - lastRestore
		restoreAge = &seconds
	}
	late := lastBackup < now-86400 || lastBackup > now
	history := s.activity.snapshot(s.store.Limits.LogHours)
	alerts := storageWarnings(history, failed, replays, late, x.Free < s.store.Limits.Reserve)
	return ok(Map{
		"recovery": latest, "usage": x, "limits": s.store.Limits, "queue": counts, "healthy": s.store.Healthy(),
		"failedAttempts": failed, "replayDifferences": replays, "methodMismatches": methods,
		"backup": lastBackup, "backupOverdue": late, "restore": lastRestore, "restoreAgeSeconds": restoreAge,
		"cacheEnabled": false, "cacheHours": 6, "diagnosticMiB": 10, "activity": history, "alerts": alerts,
	})
}

func storageWarnings(history statistics, failed, replays int64, late, reserve bool) []string {
	alerts := []string{}
	if reserve {
		alerts = append(alerts, "LOW_DISK")
	}
	if replays != 0 {
		alerts = append(alerts, "REPLAY_DIFFERENCE")
	}
	if history.ReplayRefusals > 0 {
		alerts = append(alerts, "REPLAY_REFUSED")
	}
	if failed >= 2 || history.Failures >= 2 {
		alerts = append(alerts, "REPEATED_FAILURE")
	}
	if late {
		alerts = append(alerts, "BACKUP_OVERDUE")
	}
	return alerts
}

func (s *Service) sweep(c *call) answer {
	var x struct {
		Revision string `json:"revision"`
	}
	preview := strings.HasSuffix(c.r.URL.Path, "/preview")
	if len(c.body) > 0 && !c.decode(&x) {
		return invalid()
	}
	if !preview && (x.Revision == "" || !c.match(x.Revision)) {
		return stale()
	}
	state := s.store.Space()
	r, e := s.store.Cleanup(preview, x.Revision, state.Saved*100 >= s.store.Limits.Saved*95)
	if e != nil {
		return problem(e)
	}
	c.tag(r.Revision)
	return ok(r)
}
func (s *Service) removal(c *call) answer {
	preview := c.r.Method == http.MethodGet
	var x struct {
		Confirmation string `json:"confirmation"`
		Revision     string `json:"revision"`
	}
	if !preview && (!c.decode(&x) || x.Confirmation != "delete dataset and dependent records" || !c.match(x.Revision)) {
		return stale()
	}
	r, e := s.store.Removal(c.id(), preview, x.Revision)
	if e != nil {
		return problem(e)
	}
	c.tag(r.Revision)
	if !preview {
		s.queue.recheck()
	}
	return ok(r)
}

// Expired records are invisible synchronously. Physical reclamation is
// idempotent and runs while the library is open, including after a restart.
func (s *Service) expiry() {
	t := time.NewTicker(time.Second)
	defer t.Stop()
	for {
		select {
		case <-s.ctx.Done():
			return
		case <-t.C:
			s.providers.Expire()
			s.activity.expire(s.store.Limits.LogHours)
			s.queue.mu.Lock()
			if s.ctx.Err() == nil {
				s.queue.prune()
				s.queue.start()
			}
			s.queue.mu.Unlock()
			if Now()%60 == 0 {
				s.auth.roster("")
			}
			var n int
			err := s.store.DB.QueryRow("SELECT 1 FROM records WHERE expires>0 AND expires<=? LIMIT 1", Now()).Scan(&n)
			if err != nil && err != sql.ErrNoRows {
				continue
			}
			if n == 1 || Now()%60 == 0 {
				if !s.store.SpaceUnsafe() {
					if _, e := s.store.Cleanup(false, "", false); e != nil {
						s.store.Quarantine()
					}
				}
			}
		}
	}
}
