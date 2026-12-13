// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bytes"
	"net/http/httptest"
	"slices"
	"sync"
	"testing"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestBoundedHistory(t *testing.T) {
	var l activityLog
	now := Now()
	for i := range historySize + 5 {
		l.appendLocked(observation{now, int64(i), analysisRequest, classify("CAPACITY")}, 72)
	}
	x := l.snapshot(72)
	if x.Retained != historySize || x.Rejected != historySize || x.Requests != x.Rejected || x.Codes["CAPACITY"] != historySize || len(x.Recent) != 12 || x.Recent[0].Elapsed != historySize+4 || x.Recent[11].Elapsed != historySize-7 {
		t.Fatal("missing rotation")
	}
	if len(x.Timings) != 1 || x.Timings[0].Max != historySize+4 || x.Timings[0].Total != historySize*(historySize+9)/2 {
		t.Fatal("timing window")
	}
	l.expireLocked(now+72*3600-1, 72)
	if l.count != historySize {
		t.Fatal("early expiry")
	}
	l.expireLocked(now+72*3600, 72)
	if l.count != 0 || l.ring != ([historySize]observation{}) {
		t.Fatal("deadline")
	}
	l.appendLocked(observation{now, 0, analysisRequest, 0}, 336)
	l.expireLocked(now-1, 336)
	if l.count != 0 {
		t.Fatal("future entries")
	}
	l.appendLocked(observation{now, 0, analysisRequest, 0}, 336)
	l.expireLocked(now+3600, 1)
	if l.count != 0 {
		t.Fatal("lower limit")
	}
}
func TestActivityPrivacy(t *testing.T) {
	s := &Service{store: &catalog.Store{Limits: Limits{LogHours: 72}}}
	canary := "SYNTHETIC_" + ID()
	for _, path := range []string{"/settings/providers/zenodo/credentials", "/clients", "/storage/cleanup/preview", "/session", "/" + canary} {
		if workClass("POST", path) != noActivity {
			t.Fatal("private route")
		}
	}
	recorder := httptest.NewRecorder()
	w := &workResponse{recorder, 0}
	send(w, fail(422, canary, canary))
	if !bytes.Contains(recorder.Body.Bytes(), []byte(canary)) {
		t.Fatal("empty test response")
	}
	s.observe(analysisRequest, w.reason, time.Now())
	s.finished(analysisJob, "failed", Fail(canary, canary), nil, time.Now())
	s.finished(replayJob, "cancelled", nil, nil, time.Now())
	s.finished(validationJob, "succeeded", nil, nil, time.Now())
	s.observe(replayRequest, classify("DIFFERENT"), time.Now())
	x := s.activity.snapshot(72)
	if bytes.Contains(Canon(x), []byte(canary)) || x.Codes["OTHER"] != 2 || x.ReplayRefusals != 1 || x.Workers != 3 || x.Cancellations != 1 || x.Failures != 1 || x.Rejected != 2 {
		t.Fatal("redaction or counts")
	}
	if got := storageWarnings(x, 1, 0, false, false); !slices.Equal(got, []string{"REPLAY_REFUSED"}) {
		t.Fatal(got)
	}
	all := []string{"LOW_DISK", "REPLAY_DIFFERENCE", "REPLAY_REFUSED", "REPEATED_FAILURE", "BACKUP_OVERDUE"}
	if got := storageWarnings(x, 2, 1, true, true); !slices.Equal(got, all) {
		t.Fatal(got)
	}
	if got := storageWarnings(statistics{}, 0, 0, false, false); len(got) != 0 {
		t.Fatal(got)
	}
	if got := storageWarnings(statistics{Failures: 2}, 0, 0, false, false); !slices.Equal(got, []string{"REPEATED_FAILURE"}) {
		t.Fatal(got)
	}
}

func TestActivityConcurrent(t *testing.T) {
	s := &Service{store: &catalog.Store{Limits: Limits{LogHours: 1}}}
	var g sync.WaitGroup
	for range 16 {
		g.Go(func() {
			for range 256 {
				s.observe(ingestRequest, classify("SAVED_LIMIT"), time.Now())
				s.activity.expire(1)
			}
			x := s.activity.snapshot(1)
			if x.Retained != x.Rejected || x.Retained > historySize {
				t.Error("inconsistent snapshot")
			}
		})
	}
	g.Wait()
	if s.activity.snapshot(1).Retained != historySize {
		t.Fatal("coverage")
	}
}
