// SPDX-License-Identifier: Apache-2.0
package api

import "slices"

func (t *task) dataset() string {
	if t.draft != nil {
		return t.draft.Dataset
	}
	return t.version.Dataset
}

// The queue limit counts only waiting work. A zero limit still permits
// immediate dispatch to a free slot with no earlier waiter or writer.
// The caller owns q.mu until the new task has been offered and started.
func (q *queue) room(format, dataset string) bool {
	limit := q.s.store.Limits
	return len(q.pending) < limit.Queue || len(q.pending) == 0 && !q.writers[dataset] && q.slots+q.cost(format) <= limit.Slots
}

// All operations on the rotation and writer set hold q.mu. One turn
// belongs to a principal regardless of the number of requests queued.
// A newly waiting principal joins behind existing waiters but before
// a principal that has just been served and is due for another turn.
func (q *queue) offer(t *task) {
	id := t.principal.ID
	q.pending = append(q.pending, t)
	if slices.Contains(q.turns, id) {
		return
	}
	at := len(q.turns)
	if at > 0 && q.turns[at-1] == q.last {
		at--
	}
	q.turns = slices.Insert(q.turns, at, id)
}

// Only the oldest request for each principal is eligible. A different
// principal can use a free slot while a dataset writer is busy. Once a
// heavy request has its turn, let the other slots drain.
func (q *queue) next() int {
	for _, id := range q.turns {
		for i, t := range q.pending {
			if t.principal.ID != id {
				continue
			}
			if q.writers[t.dataset()] {
				break
			}
			if q.slots+q.cost(t.format()) > q.s.store.Limits.Slots {
				return -1
			}
			return i
		}
	}
	return -1
}

func (q *queue) remove(i int, served bool) {
	id := q.pending[i].principal.ID
	q.pending = slices.Delete(q.pending, i, i+1)
	remains := slices.ContainsFunc(q.pending, func(t *task) bool { return t.principal.ID == id })
	if served || !remains {
		at := slices.Index(q.turns, id)
		q.turns = slices.Delete(q.turns, at, at+1)
		if remains {
			q.turns = append(q.turns, id)
		}
	}
	if served {
		q.last = id
	}
}
