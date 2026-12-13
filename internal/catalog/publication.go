// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"os"
	"path/filepath"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/runner"
)

// SQLite's page count inside the writer includes allocations that have
// not reached the main file yet. Counting the file alone would check the
// previous transaction on a small update.
func catalogueBytes(tx *sql.Tx) (int64, error) {
	var count, size int64
	if tx.QueryRow("PRAGMA page_count").Scan(&count) != nil ||
		tx.QueryRow("PRAGMA page_size").Scan(&size) != nil ||
		count <= 0 || count >= 1<<32 || size < 512 || size > 65536 {
		return 0, ErrStorage
	}
	return count * size, nil
}

// Publish only pointers and bounded catalogue changes. Never perform a
// worker computation, upload or outbound request within this transaction.
func (r *Reservation) Publish(write func(*sql.Tx) error) error {
	s := r.store
	s.mu.Lock()
	defer s.mu.Unlock()
	if !s.claims[r] || r.stage != "" || s.SpaceUnsafe() {
		return ErrStorage
	}
	quota := Fail("SAVED_LIMIT", "Catalogue growth would exceed the reservation. Review saved capacity.")
	disk := Fail("DISK_RESERVE", "Free disk changed during processing. Check storage before retrying.")
	x := s.space()
	if s.SpaceUnsafe() {
		return ErrStorage
	}
	if x.Admission < 0 {
		return disk
	}
	if x.Available < 0 {
		return quota
	}
	var growth int64
	err := s.Tx(func(tx *sql.Tx) error {
		before, e := catalogueBytes(tx)
		if e != nil {
			return e
		}
		if before-x.Catalogue > x.Available {
			return quota
		}
		if e := write(tx); e != nil {
			return e
		}
		after, e := catalogueBytes(tx)
		if e != nil {
			return e
		}
		growth = max(0, after-before)
		if growth > r.saved-r.spent {
			return quota
		}
		journal := runner.Allocated(filepath.Join(s.Root, "catalog.sqlite-journal"))
		remaining := x.Physical - x.JournalReserved + max(0, journalBytes-journal)
		if s.Free()-s.Limits.Reserve-controlBytes < remaining {
			return disk
		}
		if s.SpaceUnsafe() {
			return ErrStorage
		}
		return nil
	})
	if err == nil {
		r.spent += growth
	}
	return err
}

// Guard re-admission if working files cannot be reclaimed.
func (r *Reservation) Clear() {
	s := r.store
	s.mu.Lock()
	defer s.mu.Unlock()
	if r.directory == "" {
		return
	}
	if !s.claims[r] || os.RemoveAll(r.directory) != nil {
		s.Quarantine()
		return
	}
	r.directory = ""
}
