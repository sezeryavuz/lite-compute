// SPDX-License-Identifier: Apache-2.0
package api

import (
	"errors"
	"net/http"
	"slices"
	"sync"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Only classified work enters the rotating history. Keep route data,
// headers, method names, body text, inputs and individual identifiers out.
const historySize = 2048
const issueLimit = 12

type workKind uint8

const (
	noActivity workKind = iota
	ingestRequest
	preparationRequest
	analysisRequest
	replayRequest
	exportRequest
	validationJob
	analysisJob
	replayJob
)

var workLabels = [...]string{"", "import", "prepare", "analyse", "replay", "export", "validation worker", "analysis worker", "replay worker"}

func workClass(method, path string) workKind {
	if method != "PUT" && method != "POST" {
		return noActivity
	}
	switch path {
	case "/datasets/{id}/drafts", "/drafts/{id}/inspect", "/drafts/{id}/schema", "/datasets/{id}/versions", "/datasets/{id}/fetches":
		return ingestRequest
	case "/versions/{id}/transforms/preview", "/versions/{id}/transforms":
		return preparationRequest
	case "/versions/{id}/preview", "/versions/{id}/jobs":
		return analysisRequest
	case "/runs/{id}/replays/preview", "/runs/{id}/replays", "/replays/inspect", "/replays/preview", "/replays":
		return replayRequest
	case "/runs/{id}/exports/preview", "/runs/{id}/exports":
		return exportRequest
	}
	return noActivity
}

// Record an integer from this vocabulary, never the original error. Even
// a syntactically plausible new worker code has no authority to add text.
var reasons = [...]string{
	"OK", "OTHER", "CANCELLED", "CAPACITY", "SAVED_LIMIT", "DISK_RESERVE", "RESOURCE_LIMIT", "OUTPUT_LIMIT",
	"METHOD", "REFERENCE_HOLD", "BLOCKED", "DIFFERENT", "INCOMPLETE", "CORRUPT",
	"STORAGE", "SOURCE_SIZE", "FILE_FORMAT", "WORKER_UNAVAILABLE", "WORKER_FAILED", "INTERRUPTED",
	"INVALID_REQUEST", "FORBIDDEN", "NOT_FOUND", "STALE_PREVIEW", "CONFLICT", "PRECISION", "MISSING",
	"CSV", "EXACT_SCHEMA", "HEADER", "WIDTH", "INVALID_DECIMAL", "MISSING_REQUIRED", "FIELD_SIZE", "RECORD_SIZE", "ENCODING", "RANK", "DESIGN",
}

func classify(code string) uint8 {
	if at := slices.Index(reasons[:], code); at > 0 {
		return uint8(at)
	}
	return 1
}

type observation struct {
	at, elapsed int64
	kind        workKind
	reason      uint8
}
type activityLog struct {
	mu           sync.Mutex
	ring         [historySize]observation
	start, count int
}

func (l *activityLog) expireLocked(now int64, hours int) {
	// A backwards clock cannot bring old entries back into view.
	if l.count > 0 && l.ring[(l.start+l.count-1)%historySize].at > now {
		clear(l.ring[:])
		l.start, l.count = 0, 0
	}
	for l.count > 0 && l.ring[l.start].at <= now-int64(hours)*3600 {
		l.ring[l.start] = observation{}
		l.start = (l.start + 1) % historySize
		l.count--
	}
}
func (l *activityLog) expire(hours int) {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.expireLocked(Now(), hours)
}
func (l *activityLog) appendLocked(event observation, hours int) {
	l.expireLocked(event.at, hours)
	if hours <= 0 || event.kind <= noActivity || int(event.kind) >= len(workLabels) || int(event.reason) >= len(reasons) {
		return
	}
	l.ring[(l.start+l.count)%historySize] = event
	if l.count == historySize {
		l.start = (l.start + 1) % historySize
	} else {
		l.count++
	}
}

func (s *Service) observe(kind workKind, reason uint8, begin time.Time) {
	elapsed := max(0, time.Since(begin).Milliseconds())
	l := &s.activity
	l.mu.Lock()
	defer l.mu.Unlock()
	l.appendLocked(observation{Now(), elapsed, kind, reason}, s.store.Limits.LogHours)
}

func (s *Service) finished(kind workKind, state string, f *Fault, err error, begin time.Time) {
	var reason uint8
	switch {
	case errors.Is(err, catalog.ErrInvisible), errors.Is(err, catalog.ErrConflict):
		reason = classify("INTERRUPTED")
	case err != nil:
		reason = classify("STORAGE")
	case state == "succeeded":
	case state == "cancelled":
		reason = classify("CANCELLED")
	case f != nil:
		reason = classify(f.Code)
	default:
		reason = classify("INTERRUPTED")
	}
	s.observe(kind, reason, begin)
}

type workResponse struct {
	http.ResponseWriter
	reason uint8
}

func (w *workResponse) Unwrap() http.ResponseWriter { return w.ResponseWriter }

func (w *workResponse) result(a answer) {
	if a.status >= 200 && a.status < 400 {
		w.reason = 0
		return
	}
	w.reason = classify("")
	if body, ok := a.body.(Map); ok {
		if failure, ok := body["error"].(*Fault); ok && failure != nil {
			w.reason = classify(failure.Code)
		}
	}
}

type timing struct {
	Activity string `json:"activity"`
	Count    int    `json:"count"`
	Total    int64  `json:"totalMs"`
	Max      int64  `json:"maxMs"`
}
type incident struct {
	At       int64  `json:"time"`
	Activity string `json:"activity"`
	Code     string `json:"code"`
	Elapsed  int64  `json:"elapsedMs"`
}
type statistics struct {
	Limit          int            `json:"limit"`
	Retained       int            `json:"retained"`
	Requests       int            `json:"requests"`
	Rejected       int            `json:"rejected"`
	Workers        int            `json:"workers"`
	Failures       int            `json:"failed"`
	Cancellations  int            `json:"cancelled"`
	ReplayRefusals int            `json:"replayRefusals"`
	Codes          map[string]int `json:"codes"`
	Timings        []timing       `json:"timings"`
	Recent         []incident     `json:"recent"`
}

func (l *activityLog) snapshot(hours int) statistics {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.expireLocked(Now(), hours)
	var durations [len(workLabels)]timing
	x := statistics{Limit: historySize, Retained: l.count, Codes: map[string]int{}, Timings: []timing{}, Recent: []incident{}}
	for i := l.count - 1; i >= 0; i-- {
		e := l.ring[(l.start+i)%historySize]
		t := &durations[e.kind]
		t.Activity = workLabels[e.kind]
		t.Count++
		t.Total += e.elapsed
		t.Max = max(t.Max, e.elapsed)
		code := reasons[e.reason]
		if e.kind >= validationJob {
			x.Workers++
			if code == "CANCELLED" {
				x.Cancellations++
			} else if e.reason != 0 {
				x.Failures++
			}
		} else {
			x.Requests++
			if e.reason != 0 {
				x.Rejected++
			}
			if e.kind == replayRequest && (code == "DIFFERENT" || code == "CORRUPT") {
				x.ReplayRefusals++
			}
		}
		if e.reason != 0 {
			x.Codes[code]++
			if len(x.Recent) < issueLimit {
				x.Recent = append(x.Recent, incident{e.at, t.Activity, code, e.elapsed})
			}
		}
	}
	for _, t := range durations {
		if t.Count > 0 {
			x.Timings = append(x.Timings, t)
		}
	}
	return x
}
