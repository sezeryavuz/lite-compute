// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"io"
	"os"
	"path/filepath"
	"sync"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/runner"
)

// Keep the emergency margin separate from data and transient work.
// Status, withdrawal, recovery and streaming exports remain possible at
// the admission threshold. A rolling journal is shared by one DB writer.
const controlBytes int64 = 8 * MiB
const journalBytes int64 = 8 * MiB

// A reservation has one writer. All fields except immutable inputs and
// the release guard are protected by Store.mu. Objects consume the saved
// allowance as they move into place, including before their SQL attachment.
type Reservation struct {
	store                   *Store
	saved, temporary, spent int64
	worker, exact           bool
	directory, stage        string
	objects                 []string
	release                 sync.Once
}

type workload struct{ light, heavy int }

func (load *workload) include(r *Reservation) {
	if !r.worker {
		return
	}
	if r.exact {
		load.light++
	} else {
		load.heavy++
	}
}

// Queued outputs all need durable space. Scratch is reused after cleanup
// by the next occupant of a slot. The laptop permits one heavy operation
// or up to two small ones, never a mixture of the two.
func (load workload) peak(l Limits) int64 {
	light := l.WorkerBudget(true).ScratchBytes
	if l.Profile == "large" {
		heavy := min(load.heavy, l.Slots)
		return int64(heavy)*l.Scratch + int64(min(load.light, l.Slots-heavy))*light
	}
	small := int64(min(l.Slots, load.light)) * light
	if load.heavy > 0 {
		return max(small, l.Scratch)
	}
	return small
}

func (s *Store) projections(x *Space) workload {
	var jobs workload
	var activeScratch int64
	for r := range s.claims {
		remaining := r.saved - r.spent
		x.Reserved += remaining
		x.Physical += remaining + r.temporary
		// Only count our own live job directories and staging files. Prior
		// crashes and unrelated names cannot reduce a reservation.
		if r.directory != "" {
			activeScratch += min(r.ScratchLimit(), runner.Allocated(r.directory))
		}
		if r.stage != "" {
			x.Physical -= min(remaining, runner.Allocated(r.stage))
		}
		jobs.include(r)
	}
	x.ScratchReserved = max(0, jobs.peak(s.Limits)-activeScratch)
	x.Control = controlBytes
	if len(s.claims) > 0 {
		x.JournalReserved = max(0, journalBytes-runner.Allocated(filepath.Join(s.Root, "catalog.sqlite-journal")))
	}
	x.Physical += x.ScratchReserved + x.JournalReserved
	return jobs
}

func (s *Store) Reserve(saved, temp int64) (func(), error) {
	r, e := s.hold(&Reservation{saved: saved, temporary: temp})
	if e != nil {
		return nil, e
	}
	return r.Release, nil
}

func (s *Store) ReserveUpload(saved int64) (*Reservation, error) {
	return s.hold(&Reservation{saved: saved})
}

func (s *Store) ReserveWorker(saved int64, format string) (*Reservation, error) {
	return s.hold(&Reservation{saved: saved, worker: true, exact: format == "csv@1.0.0"})
}

func (s *Store) hold(r *Reservation) (*Reservation, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	x := s.space()
	if s.quarantine.Load() {
		return nil, ErrStorage
	}
	if r.saved > 0 && x.Saved*100 >= s.Limits.Saved*95 {
		if _, e := s.Cleanup(false, "", true); e != nil {
			return nil, e
		}
		x = s.space()
	}
	if s.quarantine.Load() {
		return nil, ErrStorage
	}
	if r.saved < 0 || r.temporary < 0 || (r.saved > 0 && r.saved > x.Available) {
		return nil, Fail("SAVED_LIMIT", "Export or deliberately remove data before writing.")
	}
	var before workload
	for claim := range s.claims {
		before.include(claim)
	}
	after := before
	after.include(r)
	extra := after.peak(s.Limits) - before.peak(s.Limits)
	if len(s.claims) == 0 {
		extra += journalBytes
	}
	if extra > x.Admission || r.saved > x.Admission-extra || r.temporary > x.Admission-extra-r.saved {
		return nil, Fail("DISK_RESERVE", "Free disk space or reduce the workload.")
	}
	if s.claims == nil {
		s.claims = make(map[*Reservation]bool)
	}
	r.store = s
	s.claims[r] = true
	return r, nil
}

func (r *Reservation) Release() {
	r.release.Do(func() {
		s := r.store
		s.mu.Lock()
		defer s.mu.Unlock()
		for _, id := range r.objects {
			s.publishing.Delete(id)
		}
		r.objects = nil
		delete(s.claims, r)
	})
}
func (r *Reservation) ScratchLimit() int64 {
	if !r.worker {
		return 0
	}
	return r.store.Limits.WorkerBudget(r.exact).ScratchBytes
}

// ReaderCovers checks that inspection and the ensuing catalogue write
// belong to the same library and share the original file reservation.
func (r *Reservation) ReaderCovers(s *Store, n int64) bool {
	return r != nil && r.store == s && r.worker && !r.exact && n > 0 && r.Covers(n)
}

// Recheck physical headroom before external file I/O. A successful
// metadata lookup is not sufficient to authorize a later transfer.
func (r *Reservation) Covers(n int64) bool {
	s := r.store
	s.mu.Lock()
	defer s.mu.Unlock()
	if !s.claims[r] || n < 0 || n > r.saved-r.spent || r.stage != "" {
		return false
	}
	x := s.space()
	return !s.SpaceUnsafe() && x.Admission >= 0 && x.Available >= 0
}
func (r *Reservation) Scratch() (string, error) {
	s := r.store
	s.mu.Lock()
	defer s.mu.Unlock()
	if !r.worker || !s.claims[r] || r.directory != "" || s.quarantine.Load() {
		return "", ErrStorage
	}
	if s.space().Admission < 0 {
		return "", Fail("DISK_RESERVE", "Space changed while waiting. Review available disk.")
	}
	d, e := s.Scratch()
	if e == nil {
		r.directory = d
	}
	return d, e
}

func (r *Reservation) Save(input io.Reader, limit int64) (Object, error) {
	return r.store.save(input, limit, r)
}
func (r *Reservation) SaveFile(path string, limit int64) (Object, error) {
	info, e := os.Lstat(path)
	if e != nil || !singleFile(info) || !filepath.IsLocal(relative(r.directory, path)) {
		return Object{}, ErrStorage
	}
	f, e := os.Open(path)
	if e != nil {
		return Object{}, e
	}
	defer f.Close()
	return r.Save(f, limit)
}

func relative(dir, path string) string {
	if dir == "" {
		return ""
	}
	name, e := filepath.Rel(dir, path)
	if e != nil {
		return ""
	}
	return name
}

// Check available filesystem blocks at least every MiB of streamed data.
// A reservation is a projection. Other users of the disk can still write.
type spaceWriter struct {
	s     *Store
	f     *os.File
	left  int64
	pages stagedPages
}

func (w *spaceWriter) Write(b []byte) (int, error) {
	if w.left < int64(len(b)) {
		w.left = max(int64(MiB), int64(len(b)))
		if w.s.Free() < w.s.Limits.Reserve+controlBytes+w.left || w.s.SpaceUnsafe() {
			return 0, Fail("DISK_RESERVE", "Free disk space before continuing.")
		}
	}
	n, err := w.f.Write(b)
	w.left -= int64(n)
	if err == nil {
		err = w.pages.written(w.f, n)
	}
	return n, err
}
