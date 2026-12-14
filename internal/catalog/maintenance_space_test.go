// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestControlsProtectFreeSpace(t *testing.T) {
	s := openTest(t)
	_, _, saved := saveFixture(t, s, "original")
	dir := t.TempDir()
	dest := filepath.Join(dir, "controls")
	reserve := s.Limits.Reserve
	s.Limits.Reserve = s.Free() + 1024*MiB
	if sum, e := s.ExportControls(dest); e == nil || sum != "" {
		t.Error("controls crossed the disk reserve")
	}
	if _, e := os.Lstat(dest); !errors.Is(e, os.ErrNotExist) {
		t.Error("refusal created a file")
	}
	if _, e := s.Backup(filepath.Join(dir, "backup"), "trial", nil); e == nil {
		t.Error("backup admitted")
	}
	s.Limits.Reserve = reserve
	if !s.Valid(saved) {
		t.Fatal("original lost")
	}
	out := filepath.Join(dir, "after")
	sig, e := s.ExportControls(out)
	require(t, e)
	content, e := os.ReadFile(out)
	require(t, e)
	if len(content) == 0 || Sum(content) != sig {
		t.Fatal("wrong controls checksum")
	}
}

func TestMaintenanceKeepsOutputsSeparate(t *testing.T) {
	s := openTest(t)
	_, _, saved := saveFixture(t, s, "sample")
	home := t.TempDir()
	alias := filepath.Join(home, "alias")
	require(t, os.Symlink(s.Root, alias))
	for i, where := range []string{s.Root, filepath.Join(s.Root, "scratch"), filepath.Join(alias, "objects")} {
		name := filepath.Join(where, "new-file")
		if _, e := s.ExportControls(name); e == nil {
			t.Error("controls created within the library", i)
		}
		if _, e := s.Backup(filepath.Join(where, "new-backup"), "trial", nil); e == nil {
			t.Error("backup created within the library", i)
		}
	}
	snapshot := filepath.Join(home, "snapshot")
	controls := filepath.Join(home, "controls")
	sum, e := s.Backup(snapshot, "trial", nil)
	require(t, e)
	guard, e := s.ExportControls(controls)
	require(t, e)
	shortcut := filepath.Join(home, "pointer")
	require(t, os.Symlink(snapshot, shortcut))
	inside := filepath.Join(shortcut, "objects", "restore")
	if e := Restore(inside, snapshot, sum, controls, guard); e == nil {
		t.Error("restored into snapshot")
	}
	if _, e := os.Lstat(inside); !errors.Is(e, os.ErrNotExist) {
		t.Error("destination modified snapshot")
	}
	if _, e := VerifySnapshot(snapshot, sum); e != nil {
		t.Error("damaged snapshot")
	}
	if !s.Valid(saved) {
		t.Fatal("original lost")
	}
}

func TestMaintenanceBlockAdmission(t *testing.T) {
	const block = 4096
	const reserve = 512 * MiB
	v := availableBlocks{(reserve+controlBytes)/block + 3, block}
	small := []Object{{Bytes: 1}, {Bytes: 1}}
	if !v.fits(reserve, block, small) || !v.fits(reserve, 3*block, nil) ||
		v.fits(reserve, block+1, small) || v.fits(reserve+1, block, small) ||
		v.fits(reserve, 2*block, small) || v.fits(reserve, 3*block+1, nil) {
		t.Fatal("file allocation or reserve rounding")
	}
	for _, bad := range []availableBlocks{{}, {-1, 1}, {1, 0}, {1 << 62, 4}} {
		if bad.fits(0, 0, nil) {
			t.Fatal("invalid filesystem")
		}
	}
	if v.fits(-1, 0, nil) || v.fits(0, -1, nil) || v.fits(0, 0, []Object{{Bytes: -1}}) || v.fits(0, 1<<62, nil) || v.fits(1<<62, 0, nil) {
		t.Fatal("invalid byte count")
	}
}

func TestRecoveryRechecks(t *testing.T) {
	dir := t.TempDir()
	full := freeBlocks(dir)
	pressure := full.count*full.size + 1024*MiB
	w, e := recoveryFile(filepath.Join(dir, "copy"), MiB+1, 0)
	require(t, e)
	defer w.file.Close()
	if n, e := w.Write(make([]byte, MiB)); e != nil || n != MiB {
		t.Fatal("first window", n, e)
	}
	w.reserve = pressure
	if n, e := w.Write([]byte{0}); !errors.Is(e, ErrStorage) || n != 0 {
		t.Fatal("pressure ignored")
	}
	w.reserve = 0
	if w.finish() == nil {
		t.Fatal("short write")
	}
	if n, e := w.Write([]byte{1, 2}); e == nil || n != 0 {
		t.Fatal("overrun")
	}
	if n, e := w.Write([]byte{1}); e != nil || n != 1 {
		t.Fatal("final byte", n, e)
	}
	w.reserve = pressure
	if e = w.finish(); !errors.Is(e, ErrStorage) {
		t.Fatal("sync under pressure")
	}
	info, e := w.file.Stat()
	require(t, e)
	if info.Size() != MiB+1 || info.Mode().Perm() != 0600 {
		t.Fatal("partial copy size or mode")
	}
}

func TestRecoveryParentResolution(t *testing.T) {
	s := openTest(t)
	sibling := t.TempDir()
	via := filepath.Join(sibling, "via")
	require(t, os.Symlink(filepath.Join(s.Root, "objects"), via))
	if _, e := s.ExportControls(via + "/../new-file"); e == nil {
		t.Fatal("treated link/.. as an external destination")
	}
	for _, at := range []string{s.Root, sibling} {
		if _, e := os.Lstat(filepath.Join(at, "new-file")); !errors.Is(e, os.ErrNotExist) {
			t.Fatal("created a file")
		}
	}
}

func TestMaintenanceRollsBackUnderPressure(t *testing.T) {
	s := openTest(t)
	_, _, obj := saveFixture(t, s, "science")
	limits := s.Limits
	x := s.Space()
	for _, kind := range []string{"disk", "quota"} {
		if kind == "quota" {
			s.Limits.Saved = x.Saved + x.Drafts + x.Disconnected
			dest := filepath.Join(t.TempDir(), "backup")
			if _, e := s.Backup(dest, "test", nil); e == nil {
				t.Fatal("accepted full quota")
			}
			if _, e := os.Lstat(dest); !errors.Is(e, os.ErrNotExist) {
				t.Fatal("created a partial backup")
			}
		}
		id := ID()
		attempted := false
		e := s.maintenanceTx(func(tx *sql.Tx) error {
			if _, e := tx.Exec("INSERT INTO events VALUES(?,?,?,hex(zeroblob(150000)))", id, "trial", Now()); e != nil {
				return e
			}
			attempted = true
			if kind == "disk" {
				s.Limits.Reserve = s.Free() + 1024*MiB
			}
			return nil
		})
		s.Limits = limits
		if !attempted || !errors.Is(e, ErrStorage) {
			t.Fatal("missed capacity change", kind, e)
		}
		var n int
		require(t, s.DB.QueryRow("SELECT count(*) FROM events WHERE id=?", id).Scan(&n))
		if n != 0 || !s.Valid(obj) {
			t.Fatal("incorrect rollback", kind)
		}
	}
}
