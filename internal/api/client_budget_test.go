// SPDX-License-Identifier: Apache-2.0
package api

import (
	"sync"
	"sync/atomic"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestAtomicClientAllowance(t *testing.T) {
	a, _ := NewAccess("")
	p := Principal{ID: ID(), Expires: Now() + 60, Budget: &ClientBudget{Requests: 12, Jobs: 1, UploadBytes: 100}, Usage: &ClientUsage{}}
	a.issue(p)
	// Retain a stale snapshot on purpose. Every admission consults live counters.
	var requests, jobs, uploads atomic.Int32
	var workers sync.WaitGroup
	for range 40 {
		workers.Go(func() {
			if a.debit(p, "/methods", false, 0) {
				requests.Add(1)
			}
			if a.debit(p, "/runs/{id}/replays", true, 0) {
				jobs.Add(1)
			}
			if a.debit(p, "/datasets/{id}/drafts", true, 50) {
				uploads.Add(1)
			}
		})
	}
	workers.Wait()
	spent := a.roster("")[0].Usage
	if requests.Load() != 12 || jobs.Load() != 1 || uploads.Load() != 2 || *p.Usage != (ClientUsage{}) || spent.UploadBytes != 100 || spent.LastUse == 0 {
		t.Fatal("inconsistent allowance")
	}
	if a.debit(p, "/replays", true, 0) || a.debit(p, "/versions/{id}/jobs", true, 0) || a.debit(p, "/datasets/{id}/drafts", true, -1) {
		t.Fatal("limit bypass")
	}
	if !a.debit(p, "/jobs/{id}/cancel", false, 0) || !a.debit(p, "/session", false, 0) {
		t.Fatal("no stop control")
	}
	a.revoke(p.ID)
	if a.debit(p, "/methods", false, 0) {
		t.Fatal("revocation")
	}
}
