// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func rotationQueue(profile string) *queue {
	return newQueue(&Service{ctx: context.Background(), store: &Store{Limits: Profiles[profile]}})
}
func queuedTask(id, dataset string) *task {
	return &task{principal: Principal{ID: id[:1]}, job: Job{ID: id}, version: Version{Dataset: dataset, Table: Table{Schema: Schema{Format: "csv@1.0.0"}}}}
}
func take(t *testing.T, q *queue, id string) {
	t.Helper()
	i := q.next()
	if i < 0 || q.pending[i].id() != id {
		t.Fatalf("expected %s, index %d turns=%v", id, i, q.turns)
	}
	q.remove(i, true)
}
func TestFairRotation(t *testing.T) {
	q := rotationQueue("large")
	for _, id := range []string{"a1", "a2", "a3", "a4"} {
		q.offer(queuedTask(id, "x"))
	}
	take(t, q, "a1")
	for _, id := range []string{"b1", "b2", "b3", "c1", "c2", "d1"} {
		q.offer(queuedTask(id, "x"))
	}
	for _, id := range []string{"b1", "c1", "d1", "a2", "b2", "c2", "a3", "b3", "a4"} {
		take(t, q, id)
	}
	if len(q.turns) != 0 || len(q.pending) != 0 || q.next() != -1 {
		t.Fatal("turns leaked")
	}
}
func TestCancelledRotation(t *testing.T) {
	q := rotationQueue("large")
	for _, id := range []string{"a1", "a2", "b1", "c1", "d1", "d2"} {
		q.offer(queuedTask(id, "x"))
	}
	q.remove(0, false) // a still waits
	q.remove(1, false) // b leaves
	take(t, q, "a2")
	q.offer(queuedTask("b2", "x"))
	take(t, q, "c1")
	take(t, q, "d1")
	q.offer(queuedTask("e1", "x"))
	take(t, q, "b2")
	take(t, q, "e1")
	take(t, q, "d2")
}
func TestDatasetAndJobSlots(t *testing.T) {
	q := rotationQueue("laptop")
	const small = "csv@1.0.0"
	if !q.acquire(small, "d") || q.acquire(small, "d") || q.acquire("csv", "x") || !q.acquire(small, "x") || q.acquire(small, "") {
		t.Fatal("overlapping synchronous writers or slots")
	}
	q.release(small, "d")
	q.release(small, "x")
	if q.slots != 0 || len(q.writers) != 0 {
		t.Fatal("missing release")
	}
	q.writers["d"] = true
	q.slots = 1
	q.offer(&task{principal: Principal{ID: "a"}, draft: &Draft{Dataset: "d", Validation: &Validation{ID: "a1", Schema: Schema{Format: small}}}})
	q.offer(queuedTask("a2", "x"))
	q.offer(queuedTask("b1", "x"))
	// A second client can use another dataset. Never pass a1 with a2.
	take(t, q, "b1")
	if q.next() != -1 {
		t.Fatal("concurrent writer")
	}
	q.slots = 0
	delete(q.writers, "d")
	take(t, q, "a1")
	heavy := queuedTask("b2", "x")
	heavy.version.Table.Schema.Format = "csv"
	q.offer(heavy)
	q.slots = 1
	if q.next() != -1 || q.acquire(small, "") {
		t.Fatal("heavy job starved")
	}
	q.slots = 0
	take(t, q, "b2")
	take(t, q, "a2")
}

func TestNoWaitingRoom(t *testing.T) {
	q := rotationQueue("laptop")
	q.s.store.Limits.Queue = 0
	if !q.room("csv", "a") || !q.room("csv@1.0.0", "a") {
		t.Fatal("idle work rejected")
	}
	if !q.acquire("csv@1.0.0", "a") {
		t.Fatal("first slot")
	}
	if q.room("csv@1.0.0", "a") || q.room("csv", "b") || !q.room("csv@1.0.0", "b") {
		t.Fatal("accepted a waiting task or rejected immediate work")
	}
	if !q.acquire("csv@1.0.0", "b") || q.room("csv@1.0.0", "c") {
		t.Fatal("no free slot")
	}
	q.release("csv@1.0.0", "b")
	q.release("csv@1.0.0", "a")
	q.s.store.Limits.Queue = 1
	q.offer(queuedTask("a1", "a"))
	if q.room("csv", "c") {
		t.Fatal("jumped a full queue")
	}
}
