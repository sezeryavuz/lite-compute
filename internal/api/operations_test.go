// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestOperationWaiters(t *testing.T) {
	var locks operationLocks
	const key = "same"
	ctx, end := context.WithTimeout(t.Context(), 3*time.Second)
	defer end()
	unlock, ok := locks.take(ctx, key)
	if !ok {
		t.Fatal("first request")
	}
	release, ok := locks.take(ctx, "second")
	if !ok {
		t.Fatal("unrelated request blocked")
	}
	release()
	waiting, stop := context.WithCancel(ctx)
	left := make(chan bool, 1)
	go func() { _, acquired := locks.take(waiting, key); left <- acquired }()
	stop()
	if <-left {
		t.Fatal("cancelled request acquired")
	}
	var active, done atomic.Int32
	var workers sync.WaitGroup
	for range 100 {
		workers.Go(func() {
			release, ok := locks.take(ctx, key)
			if !ok {
				t.Error("lost notification")
				return
			}
			defer release()
			if active.Add(1) != 1 {
				t.Error("concurrent writers")
			}
			done.Add(1)
			active.Add(-1)
		})
	}
	unlock()
	workers.Wait()
	if len(locks.active) != 0 || done.Load() != 100 {
		t.Fatal("unreleased keys or missing requests")
	}
}
