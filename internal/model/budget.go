// SPDX-License-Identifier: Apache-2.0
package model

// WorkerBudget describes the maximum per worker, excluding the coordinator.
// The query buffer is part of the memory allowance. Scratch is disk space.
// A job uses a single deadline across its successive stages.
type WorkerBudget struct {
	MemoryMiB       int   `json:"memoryMiB"`
	BufferMiB       int   `json:"bufferMiB"`
	ScratchBytes    int64 `json:"scratchBytes"`
	DeadlineSeconds int   `json:"deadlineSeconds"`
}

func (l Limits) WorkerBudget(exact bool) WorkerBudget {
	b := WorkerBudget{MemoryMiB: 704, BufferMiB: l.Buffer, ScratchBytes: l.Scratch, DeadlineSeconds: l.Deadline}
	if exact {
		b.MemoryMiB = 320
		b.BufferMiB = 0
		b.ScratchBytes = min(l.Scratch, 64*MiB)
	} else if l.Profile == "large" {
		b.MemoryMiB = 1536
	}
	return b
}
