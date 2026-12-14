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

func controlFloor(quota int64) int64 {
	// Eight MiB for all standard profiles. Scale down in complete pages
	// for an operator who chooses a smaller quota.
	return min(controlBytes, quota/128) / 4096 * 4096
}

// Control serializes small control records, including export manifests.
// No worker, raw content, provider call or payload staging is allowed here.
// A first tier is available to exports even when ordinary writes are closed.
// Keep the final eighth for stopping work and withdrawing or removing data.
func (s *Store) Control(critical bool, write func(*sql.Tx) error) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	x := s.space()
	if s.SpaceUnsafe() {
		return ErrStorage
	}
	const limit = 256 * 1024
	saved := x.Available + x.SavedControl
	disk := x.Admission + x.Control
	if !critical {
		saved -= controlFloor(s.Limits.Saved) / 8
		disk -= controlBytes / 8
	}
	quota := Fail("SAVED_LIMIT", "Control allowance exhausted. Review saved data and active exports.")
	full := Fail("DISK_RESERVE", "Control space is low. Free disk before retrying.")
	if !critical && saved < 0 {
		return quota
	}
	// Leave room for the rollback journal and page splits.
	if disk < 2*limit {
		return full
	}
	return s.Tx(func(tx *sql.Tx) error {
		before, e := catalogueBytes(tx)
		if e != nil {
			return e
		}
		if e = write(tx); e != nil {
			return e
		}
		after, e := catalogueBytes(tx)
		if e != nil {
			return e
		}
		if after-before > limit || after-before > max(0, saved-max(0, before-x.Catalogue)) {
			return quota
		}
		if s.Free() < s.Limits.Reserve+x.Physical+limit {
			return full
		}
		return nil
	})
}
