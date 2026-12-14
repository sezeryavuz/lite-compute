// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type task struct {
	draft       *Draft
	job         Job
	version     Version
	principal   Principal
	ctx         context.Context
	cancel      context.CancelFunc
	claim       *Reservation
	detailLimit int64
}
type queue struct {
	mu      sync.Mutex
	wait    sync.WaitGroup
	s       *Service
	pending []*task
	active  map[string]*task
	slots   int
	last    string
	turns   []string
	writers map[string]bool
	reads   map[*liveRead]bool
}

func (t *task) id() string {
	if t.draft != nil {
		return t.draft.Validation.ID
	}
	return t.job.ID
}
func (t *task) source() string {
	if t.draft != nil {
		return t.draft.ID
	}
	return t.version.ID
}
func (t *task) format() string {
	if t.draft != nil {
		return t.draft.Validation.Schema.Format
	}
	return t.version.Table.Schema.Format
}

func newQueue(s *Service) *queue {
	return &queue{s: s, active: map[string]*task{}, writers: map[string]bool{}, reads: map[*liveRead]bool{}}
}
func (q *queue) cost(format string) int {
	if format == "csv@1.0.0" || q.s.store.Limits.Profile == "large" {
		return 1
	}
	return q.s.store.Limits.Slots
}
func (q *queue) acquire(format, dataset string) bool {
	q.mu.Lock()
	defer q.mu.Unlock()
	if len(q.pending) > 0 || q.writers[dataset] || q.slots+q.cost(format) > q.s.store.Limits.Slots {
		return false
	}
	if dataset != "" {
		q.writers[dataset] = true
	}
	q.slots += q.cost(format)
	return true
}
func (q *queue) release(format, dataset string) {
	q.mu.Lock()
	defer q.mu.Unlock()
	delete(q.writers, dataset)
	q.slots -= q.cost(format)
	q.start()
}
func (q *queue) enqueue(j Job, v Version, p Principal, recovering bool, key string) answer {
	q.mu.Lock()
	defer q.mu.Unlock()
	st := q.s.store
	if st.SpaceUnsafe() {
		return storage()
	}
	if !q.s.installed(j.Recipe, v.Table.Schema.Format) {
		return fail(422, "METHOD", "Choose an available implementation.")
	}
	if !q.room(v.Table.Schema.Format, v.Dataset) {
		return busy()
	}
	if fault := v.CheckLimits(st.Limits); fault != nil {
		return problem(fault)
	}
	estimate := int64(min(v.Table.Rows, st.Limits.V))*512 + 2*MiB
	if v.Table.Schema.Format == "csv@1.0.0" {
		estimate = int64(v.Table.Rows)*256 + MiB
	}
	detailLimit := min(st.Limits.Scratch, 256*MiB, estimate)
	estimate = detailLimit + reviewMetadata
	if v.Table.Schema.Format != "csv@1.0.0" {
		estimate += int64(maskSize(v.Table.Rows)) * 2
	}
	if j.Reference != nil && v.Table.Schema.Format != "csv@1.0.0" {
		g, err := q.s.lineage(p, v.ID)
		if err != nil {
			return problem(err)
		}
		if fault := g.checkLimits(st.Limits); fault != nil {
			return problem(fault)
		}
		var cost prepareCost
		if f := cost.inherit(g); f != nil {
			return problem(f)
		}
	}
	claim, e := st.ReserveWorker(estimate, v.Table.Schema.Format)
	if e != nil {
		return problem(e)
	}
	if !recovering {
		e = claim.Publish(func(tx *sql.Tx) error {
			if !q.s.auth.valid(p) {
				return ErrInvisible
			}
			var n int
			if tx.QueryRow("SELECT COUNT(*) FROM records WHERE kind='job'").Scan(&n) != nil {
				return ErrStorage
			}
			if n >= st.Limits.Attempts {
				return Fail("SAVED_LIMIT", "Attempt limit reached.")
			}
			if _, e := All(tx, v.ID); e != nil {
				return e
			}
			if e := Put(tx, j.ID, "job", v.Dataset, j, 0, v.ID); e != nil {
				return e
			}
			return finishOperation(tx, key, 202, "job:"+j.ID)
		})
		if e != nil {
			claim.Release()
			return problem(e)
		}
	}
	ctx, cancel := q.s.lifetime(q.s.ctx, p, v.ID, j.ReferenceRun, j.DiagnosticDraft)
	q.offer(&task{job: j, version: v, principal: p, ctx: ctx, cancel: cancel, claim: claim, detailLimit: detailLimit})
	q.start()
	return answer{202, j}
}
func (q *queue) start() {
	for len(q.pending) > 0 && q.s.ctx.Err() == nil && !q.s.store.SpaceUnsafe() {
		i := q.next()
		if i < 0 {
			return
		}
		t := q.pending[i]
		slots := q.cost(t.format())
		q.remove(i, true)
		q.slots += slots
		q.writers[t.dataset()] = true
		q.active[t.id()] = t
		q.wait.Go(func() {
			defer func() {
				q.mu.Lock()
				defer q.mu.Unlock()
				delete(q.active, t.id())
				delete(q.writers, t.dataset())
				t.cancel()
				t.claim.Release()
				q.slots -= slots
				q.start()
			}()
			if t.draft != nil {
				q.validate(t)
			} else {
				q.execute(t)
			}
		})
	}
}

// Obsolete or deleted work cannot publish. A failed terminal write must
// disable admission until the durable state can be checked exclusively.
func (q *queue) checkTransition(err error) {
	if err != nil && !errors.Is(err, ErrConflict) && !errors.Is(err, ErrInvisible) {
		q.s.store.Quarantine()
	}
}
func (q *queue) execute(t *task) {
	begin := time.Now()
	s := q.s
	st := s.store
	j := t.job
	v := t.version
	e := st.Tx(func(tx *sql.Tx) error {
		if e := Get(tx, j.ID, "job", &j); e != nil {
			return e
		}
		if j.State != "queued" {
			return ErrConflict
		}
		j.State = "running"
		j.Progress = 10
		return Update(tx, j.ID, j)
	})
	kind := analysisJob
	if j.Reference != nil {
		kind = replayJob
	}
	if e != nil {
		q.checkTransition(e)
		s.finished(kind, "", nil, e, begin)
		return
	}
	var r Run
	failure := Fail("INTERRUPTED", "Execution interrupted. Review before starting a new attempt.")
	defer func() {
		_ = recover()
		record := func(tx *sql.Tx) error {
			var current Job
			if e := Get(tx, j.ID, "job", &current); e != nil {
				return e
			}
			switch current.State {
			case "cancelled", "failed", "succeeded":
				return nil
			case "cancelling":
				j.State = "cancelled"
			default:
				_, e := All(tx, v.ID)
				if e != nil || t.ctx.Err() != nil || !s.auth.valid(t.principal) {
					j.State = "failed"
					j.Error = Fail("INTERRUPTED", "Access expired or execution stopped.")
				} else if failure != nil {
					j.State = "failed"
					j.Error = failure
				} else {
					j.State = "succeeded"
					j.Run = r.ID
					if e := Put(tx, r.ID, "run", j.Dataset, r, 0, j.ID); e != nil {
						return e
					}
					if e := Attach(tx, r.ID, "membership", r.Membership); e != nil {
						return e
					}
					if e := Attach(tx, r.ID, "detail", r.Detail); e != nil {
						return e
					}
				}
			}
			j.Progress = 100
			return Update(tx, j.ID, j)
		}
		var err error
		if failure == nil {
			err = t.claim.Publish(record)
			var capacity *Fault
			if errors.As(err, &capacity) {
				failure = capacity
				j.Run = ""
				err = st.Tx(record)
			}
		} else {
			err = st.Tx(record)
		}
		q.checkTransition(err)
		s.finished(kind, j.State, j.Error, err, begin)
	}()
	if !s.installed(j.Recipe, v.Table.Schema.Format) || !s.allowed(t.principal, v.ID) || !s.auth.valid(t.principal) || j.Reference == nil && !st.Valid(v.Input()) {
		return
	}
	dir, e := t.claim.Scratch()
	if e != nil {
		failure = Fail("DISK_RESERVE", "Review the free disk before retrying.")
		return
	}
	defer t.claim.Clear()
	ctx, cancel := context.WithTimeout(t.ctx, time.Duration(st.Limits.Deadline)*time.Second)
	defer cancel()
	g, e := s.lineage(t.principal, v.ID)
	if e != nil {
		return
	}
	if fault := g.review().fault(); fault != nil {
		failure = fault
		return
	}
	limits := st.Limits
	limits.Scratch = t.claim.ScratchLimit()
	input := st.Path(v.Input())
	if j.Reference != nil {
		var err *Fault
		input, err = s.rebuild(ctx, t.principal, g, dir, &limits)
		if err != nil {
			failure = err
			return
		}
		dir = filepath.Join(dir, "analysis")
		if os.Mkdir(dir, 0700) != nil {
			return
		}
	}
	o := s.engine.Run(ctx, Request{Action: "run", Schema: v.Table.Schema, Recipe: j.Recipe, Limits: limits}, input, "", dir)
	if o.Error != nil {
		failure = o.Error
		return
	}
	if o.Result == nil || o.Result.Counts.Total != v.Table.Rows {
		return
	}
	detail, e := t.claim.SaveFile(filepath.Join(dir, "detail"), t.detailLimit)
	if e != nil {
		var cap *Fault
		if errors.As(e, &cap) {
			failure = cap
			if cap.Code == "SOURCE_SIZE" {
				failure = Fail("OUTPUT_LIMIT", "Diagnostic output exceeded the profile limit.")
			}
		}
		return
	}
	membership, e := saveMembership(t.claim, dir, o.Result, v.Table.Schema.Format == "csv@1.0.0", pairedOrder(j.Recipe["method"]))
	if e != nil || ctx.Err() != nil || !s.auth.valid(t.principal) || !s.allowed(t.principal, v.ID) {
		return
	}
	h := o.Result.Hashes
	env := observedEnvironment(g.environment(s.env, j.Reference != nil), o.BLASTargets)
	g.fingerprint(h, j.Recipe, env)
	h["counts"] = Digest(o.Result.Counts)
	h["diagnostics"] = detail.SHA
	h["warnings"] = Digest(o.Result.Warnings)
	h["estimates"] = Digest(o.Result.Estimates)
	h["exclusions"] = Digest(o.Result.Exclusions)
	r = Run{ID: ID(), Job: j.ID, Version: v.ID, Dataset: v.Dataset, Recipe: j.Recipe, Created: Now(), Environment: env, Result: *o.Result, Detail: detail, Membership: membership}
	h["summary"] = Digest(summaryEstimates(r))
	if j.Reference != nil {
		var compared Map
		if (j.DiagnosticDraft != "" || j.ReferenceRun != "") && h["diagnostics"] != j.Reference.Hashes["diagnostics"] {
			var reference Object
			if j.ReferenceRun != "" {
				var original Run
				if Get(st.DB, j.ReferenceRun, "run", &original) == nil && original.Version == v.ID && s.allowed(t.principal, original.ID) {
					reference = original.Detail
				}
			} else {
				var u Draft
				if Get(st.DB, j.DiagnosticDraft, "draft", &u) == nil && u.Dataset == v.Dataset {
					reference = u.Raw
				}
			}
			if reference.ID == "" || reference.SHA != j.Reference.Hashes["diagnostics"] || !st.Valid(reference) {
				failure = Fail("INCOMPLETE", "Reference diagnostics have expired or changed.")
				return
			}
			comparison := Request{Action: "compare-diagnostics", Limits: limits, Recipe: Map{
				"method": j.Recipe["method"], "operation": j.Recipe["operation"],
				"distribution": j.Recipe["distribution"],
			}}
			outcome := s.engine.Run(ctx, comparison, st.Path(reference), st.Path(detail), dir)
			if outcome.Error != nil {
				failure = Fail("CORRUPT", "Check diagnostic reference rows and resource limits.")
				return
			}
			compared = outcome.Comparison
		}
		r.Verification = verify(*j.Reference, r, compared)
	}
	failure = nil
}
func (a *Access) valid(p Principal) bool {
	if p.ID == "recovery" && p.Owner {
		return true
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	for _, v := range a.sessions {
		if v.ID == p.ID && v.Expires > Now() {
			return true
		}
	}
	return false
}
func (q *queue) cancelLocked(id string) {
	if t := q.active[id]; t != nil {
		t.cancel()
	}
	for i, t := range q.pending {
		if t.id() == id {
			t.cancel()
			t.claim.Release()
			q.remove(i, false)
			q.start()
			break
		}
	}
}

func (q *queue) recheck() {
	q.mu.Lock()
	defer q.mu.Unlock()
	for reader := range q.reads {
		if !q.s.auth.valid(reader.principal) {
			reader.cancel()
			continue
		}
		if reader.dataset != "" {
			d, e := Data(q.s.store.DB, reader.dataset)
			if e != nil || !reader.principal.sees(reader.dataset) || !reader.principal.permitted(d) {
				reader.cancel()
				continue
			}
		}
		for _, id := range reader.records {
			if !q.s.allowed(reader.principal, id) {
				reader.cancel()
				break
			}
		}
	}
	for _, t := range q.active {
		if !q.s.auth.valid(t.principal) || !q.s.allowed(t.principal, t.source()) {
			t.cancel()
		}
	}
	for _, t := range q.pending {
		if !q.s.auth.valid(t.principal) || !q.s.allowed(t.principal, t.source()) {
			t.cancel()
		}
	}
	q.prune()
	q.start()
}
func (s *Service) recoverJobs() error {
	db := s.store.DB
	rows, e := db.Query("SELECT doc FROM records WHERE kind='job' AND json_extract(CAST(doc AS TEXT),'$.state') IN ('running','queued','cancelling') ORDER BY rowid")
	if e != nil {
		return e
	}
	var jobs []Job
	for rows.Next() {
		var b []byte
		var j Job
		if rows.Scan(&b) != nil || Decode(b, &j) != nil {
			rows.Close()
			return ErrStorage
		}
		jobs = append(jobs, j)
	}
	if rows.Err() != nil || rows.Close() != nil {
		return ErrStorage
	}
	for _, j := range jobs {
		reason := Fail("INTERRUPTED", "Interrupted during restart.")
		if j.State == "queued" && j.OwnerSubmitted {
			var v Version
			if Get(db, j.Version, "version", &v) == nil {
				if f := CheckThresholds(v.Table.Schema, j.Recipe); f != nil {
					reason = f
				} else if f := savedLevels(v.Table.Schema, j.Recipe, j.NumericLevels); f != nil {
					reason = f
				} else if s.queue.enqueue(j, v, Principal{Owner: true, ID: "recovery"}, true, "").status == 202 {
					continue
				}
			}
		}
		if j.State == "cancelling" {
			j.State = "cancelled"
		} else {
			j.State = "failed"
			j.Error = reason
		}
		j.Progress = 100
		if e := s.store.Tx(func(tx *sql.Tx) error { return Update(tx, j.ID, j) }); e != nil {
			return e
		}
	}
	return nil
}
func (s *Service) job(c *call) answer {
	var j Job
	if !s.get(c, c.id(), "job", &j) {
		return hidden()
	}
	if c.r.Method == "POST" {
		q := s.queue
		q.mu.Lock()
		defer q.mu.Unlock()
		e := s.store.Tx(func(tx *sql.Tx) error {
			if Get(tx, j.ID, "job", &j) != nil {
				return ErrInvisible
			}
			switch j.State {
			case "queued":
				j.State = "cancelled"
				j.Progress = 100
			case "running":
				j.State = "cancelling"
			default:
				return nil
			}
			return Update(tx, j.ID, j)
		})
		if e != nil {
			return problem(e)
		}
		q.cancelLocked(j.ID)
	}
	if !c.p.has("data:read") {
		j.Recipe = nil
		j.Reference = nil
		j.DiagnosticDraft = ""
		j.ReferenceRun = ""
		j.OwnerSubmitted = false
		j.NumericLevels = ""
		if j.Error != nil {
			j.Error.Records = nil
			j.Error.Column = ""
		}
	}
	return ok(j)
}

func (s *Service) analysis(c *call) answer {
	if !c.p.has("data:read") || !c.p.has("methods:read") {
		return denied()
	}
	var v Version
	if !s.get(c, c.id(), "version", &v) {
		return hidden()
	}
	var recipe Map
	if !c.decode(&recipe) {
		return invalid()
	}
	if recipe["method"] == "tukey@1.0.0" || recipe["method"] == "games_howell@1.0.0" {
		return fail(422, "REFERENCE_HOLD", "Unresolved post-hoc reference.")
	}
	if !s.installed(recipe, v.Table.Schema.Format) {
		return fail(422, "METHOD", "Choose an available implementation.")
	}
	if fault := v.CheckLimits(s.store.Limits); fault != nil {
		return problem(fault)
	}
	if len(v.Inputs) > 0 {
		if hold, err := s.reviewPreparation(c.p, v.ID); err != nil {
			return problem(err)
		} else if f := hold.fault(); f != nil {
			return problem(f)
		}
	}
	if f := CheckThresholds(v.Table.Schema, recipe); f != nil {
		return problem(f)
	}
	tag := s.ticket(c, []any{v, recipe, s.env})
	if strings.HasSuffix(c.r.URL.Path, "/jobs") {
		if !c.match(tag) {
			return stale()
		}
		return s.submit(c, v, recipe, nil, "", "")
	}
	if !s.queue.acquire(v.Table.Schema.Format, "") {
		return busy()
	}
	defer s.queue.release(v.Table.Schema.Format, "")
	if !s.store.Valid(v.Input()) {
		return storage()
	}
	return s.requestWork(c, []string{v.ID}, Request{Action: "preview", Schema: v.Table.Schema, Recipe: recipe}, s.store.Path(v.Input()), "", func(o Output, _ string) answer {
		if !s.auth.valid(c.p) || !s.allowed(c.p, v.ID) {
			return hidden()
		}
		c.tag(tag)
		return ok(Map{"version": v.ID, "recipe": recipe, "population": o.Result, "estimate": s.store.Limits.WorkerBudget(v.Table.Schema.Format == "csv@1.0.0")})
	})
}
func (s *Service) submit(c *call, v Version, recipe Map, ref *Reference, diagnosticDraft, referenceRun string) answer {
	j := Job{ID: ID(), OwnerSubmitted: c.p.Owner, Dataset: v.Dataset, Version: v.ID, State: "queued", Recipe: recipe, Created: Now(), Reference: ref, DiagnosticDraft: diagnosticDraft, ReferenceRun: referenceRun}
	if usesFloatLevels(v.Table.Schema, recipe) {
		j.NumericLevels = NumericLevels
	}
	a := s.queue.enqueue(j, v, c.p, false, c.operation)
	if a.status == 202 {
		c.w.Header().Set("Location", "/api/v1/jobs/"+j.ID)
	}
	return a
}
