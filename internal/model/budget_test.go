// SPDX-License-Identifier: Apache-2.0
package model

import "testing"

func TestWorkerBudgets(t *testing.T) {
	for _, tc := range []struct {
		profile              string
		memory, buffer, wall int
		scratch              int64
	}{
		{"small", 704, 192, 90, 512 * MiB},
		{"laptop", 704, 192, 120, 1024 * MiB},
		{"large", 1536, 768, 600, 8192 * MiB},
	} {
		t.Run(tc.profile, func(t *testing.T) {
			l := Profiles[tc.profile]
			full := WorkerBudget{tc.memory, tc.buffer, tc.scratch, tc.wall}
			if got := l.WorkerBudget(false); got != full {
				t.Errorf("typed %+v, want %+v", got, full)
			}
			if got := l.WorkerBudget(true); got != (WorkerBudget{320, 0, 64 * MiB, tc.wall}) {
				t.Errorf("exact %+v", got)
			}
			// Operator limits and the active reservation can narrow disk and time.
			l.Scratch, l.Deadline, l.Buffer = 49*MiB, 17, 29
			if got := l.WorkerBudget(true); got != (WorkerBudget{320, 0, 49 * MiB, 17}) {
				t.Errorf("reduced exact %+v", got)
			}
			if got := l.WorkerBudget(false); got != (WorkerBudget{tc.memory, 29, 49 * MiB, 17}) {
				t.Errorf("reduced typed %+v", got)
			}
		})
	}
}
