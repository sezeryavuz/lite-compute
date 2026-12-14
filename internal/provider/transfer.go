// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"path/filepath"
	"strings"
	"time"
)

func (f *File) Format() string {
	if f == nil || !f.valid() {
		return ""
	}
	return strings.TrimPrefix(filepath.Ext(f.Key), ".")
}

// ReviewBytes covers one quarantined object and its draft catalogue
// entry. Worker scratch and journal space are admitted separately.
func (f *File) ReviewBytes() int64 {
	if f == nil || !f.valid() {
		return 0
	}
	return f.Size + 65536
}

// A transfer continues through quarantine and the isolated reader, even
// though the provider's payload accounting finishes when the stream ends.
type Transfer struct {
	owner      *Manager
	generation string
	ctx        context.Context
	stop       func()
}

func (p *Manager) BeginTransfer(parent context.Context, actor, epoch string) *Transfer {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	if !p.permits(actor, epoch, "file") || p.credentialed() || parent.Err() != nil {
		return nil
	}
	duration := time.Duration(p.st.Limits.Deadline) * time.Second
	ctx, cancel := context.WithTimeout(parent, min(duration, time.Unix(p.current.expiry, 0).Sub(p.now())))
	detach := context.AfterFunc(p.current.ctx, cancel)
	return &Transfer{p, p.current.generation, ctx, func() { detach(); cancel() }}
}
func (t *Transfer) Context() context.Context { return t.ctx }
func (t *Transfer) Close()                   { t.stop() }

// Linearize publishing the inspected object with disconnect and replacement.
// Never run networking, reader work or queue operations while holding this lock.
func (t *Transfer) Publish(save func() bool) bool {
	p := t.owner
	p.mu.Lock()
	defer p.mu.Unlock()
	p.expire()
	if t.ctx.Err() != nil || p.current.generation != t.generation {
		return false
	}
	if !save() {
		p.last = "STORAGE"
		p.lastAt = p.now().Unix()
	}
	return true
}

func (t *Transfer) Reject() {
	p := t.owner
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.current.generation == t.generation {
		p.last = "FILE_FORMAT"
		p.lastAt = p.now().Unix()
	}
}
