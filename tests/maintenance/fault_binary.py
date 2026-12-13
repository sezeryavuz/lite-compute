# SPDX-License-Identifier: Apache-2.0
"""Build an ephemeral crash-test executable. Only the Go overlay contains cut points."""

import contextlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# No user-selected code or source replacements. Each anchor must occur exactly once.
# The overlay is local to this invocation and is never used by the installer.
extra = r"""
var trialTransactions sync.Map
var trialFiles atomic.Int32

func trialCut(name string) {
    if name=="staged"{trialFiles.Add(1)}
    target:=os.Getenv("LC_TRIAL_BOUNDARY")
    if target==name || (trialFiles.Load()==2 && target=="next."+name) {
        // SIGKILL prevents deferred rollbacks, unlinking and graceful shutdown.
        if unix.Kill(os.Getpid(), unix.SIGKILL) != nil { os.Exit(88) }
        select {}
    }
}

func TrialMark(tx *sql.Tx, name string) {
    trialTransactions.Store(tx, name)
    trialCut(name + ".write")
}
"""


def transform(src, *changes):
    for old, new in changes:
        assert src.count(old) == 1, "Re-audit interrupted write boundaries"
        src = src.replace(old, new)
    return src


def replacements():
    base = Path("internal/catalog")
    store = base / "store.go"
    modified = transform(
        store.read_text(),
        (
            "return tx.Commit()",
            """
            name, recorded := trialTransactions.LoadAndDelete(tx)
            if recorded {trialCut(name.(string) + ".commit")}
            err := tx.Commit()
            if recorded && err == nil {trialCut(name.(string) + ".visible")}
            return err""",
        ),
        ("defer os.Remove(f.Name())", 'trialCut("staged"); defer os.Remove(f.Name())'),
        ("if n > limit {", 'trialCut("written"); if n > limit {'),
        (
            "if f.Sync() != nil || f.Close() != nil {",
            """if f.Sync() != nil {return Object{}, ErrStorage}
            trialCut("synced")
            if f.Close() != nil {""",
        ),
        (
            "if os.Rename(f.Name(), p) != nil || syncDir(filepath.Dir(p)) != nil || syncDir(filepath.Dir(f.Name())) != nil {",
            """trialCut("closed")
            if os.Rename(f.Name(), p) != nil {return Object{}, ErrStorage}
            trialCut("renamed")
            if syncDir(filepath.Dir(p)) != nil {return Object{}, ErrStorage}
            trialCut("object-dir")
            if syncDir(filepath.Dir(f.Name())) != nil {""",
        ),
        ("x := s.Space()", 'trialCut("staging-dir"); x := s.Space()'),
        (
            '_, e := tx.Exec("INSERT INTO parts',
            'trialCut("object."+role); _, e := tx.Exec("INSERT INTO parts',
        ),
        ("role)\n\treturn e", 'role)\n\ttrialCut("link."+role)\n\treturn e'),
        ("for _, parent := range parents {", "TrialMark(tx, kind); for _, parent := range parents {"),
        (
            "}\n\treturn nil\n}\n\ntype Query",
            'trialCut(kind+".parent")\n\t}\n\treturn nil\n}\n\ntype Query',
        ),
        (
            "n, e := r.RowsAffected()",
            """
            switch row := v.(type) {
            case Job: TrialMark(tx, row.State)
            case Draft:
                if row.Validation!=nil {TrialMark(tx, "review-"+row.Validation.State)
                } else if row.Table == nil {TrialMark(tx,"cleared")} else {TrialMark(tx,"validated")}
            }
            n, e := r.RowsAffected()""",
        ),
    )
    yield store, modified + extra
    retention = base / "retention.go"
    yield (
        retention,
        transform(
            retention.read_text(),
            (
                'if _, e = tx.Exec("DELETE FROM datasets',
                'trialCut("removed-records"); if _, e = tx.Exec("DELETE FROM datasets',
            ),
            (
                '_, e = tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "deleted"',
                'TrialMark(tx,"removed"); _, e = tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "deleted"',
            ),
            (
                'return r, syncDir(filepath.Join(s.Root, "objects"))',
                'trialCut("removed-files"); return r, syncDir(filepath.Join(s.Root, "objects"))',
            ),
        ),
    )
    api = Path("internal/api")
    data = api / "data.go"
    yield (
        data,
        transform(
            data.read_text(),
            (
                'if err := finishOperation(tx, c.operation, 201, "dataset:"',
                'TrialMark(tx,"dataset"); if err := finishOperation(tx, c.operation, 201, "dataset:"',
            ),
            (
                'return finishOperation(tx, c.operation, 201, "version:"',
                'TrialMark(tx,"frozen"); return finishOperation(tx, c.operation, 201, "version:"',
            ),
            (
                '_, e := tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "revoked"',
                'TrialMark(tx, "withdrawn"); _, e := tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "revoked"',
            ),
        ),
    )
    snapshot = base / "snapshot.go"
    yield (
        snapshot,
        transform(
            snapshot.read_text(),
            (
                "db, e := catalogueConnection(stage)",
                'trialCut("backup.private"); db, e := catalogueConnection(stage)',
            ),
            ("current := s.Space()", 'trialCut("backup.filtered"); current := s.Space()'),
            ("return db.Close()", 'trialCut("backup.catalogue"); return db.Close()'),
            (
                'if e = syncDir(filepath.Join(dst, "objects"))',
                'trialCut("backup.objects"); if e = syncDir(filepath.Join(dst, "objects"))',
            ),
            ("digest := Sum(b)", 'trialCut("backup.index"); digest := Sum(b)'),
            (
                'for _, sub := range []string{"objects"',
                'trialCut("restore.marker"); for _, sub := range []string{"objects"',
            ),
            (
                'if e = copyVerified(filepath.Join(from, "objects"',
                'trialCut("restore.catalogue"); if e = copyVerified(filepath.Join(from, "objects"',
            ),
            (
                's, e := open(root, "", false, true, false, "")',
                'trialCut("restore.objects"); s, e := open(root, "", false, true, false, "")',
            ),
            ("if e = os.Remove(marker)", 'trialCut("restore.verified"); if e = os.Remove(marker)'),
            ("return syncDir(root)", 'trialCut("restore.unmarked"); return syncDir(root)'),
        ),
    )
    upgrade = base / "upgrade.go"
    yield (
        upgrade,
        transform(
            upgrade.read_text(),
            ("digest, e := s.Backup", 'trialCut("migration.begin"); digest, e := s.Backup'),
            ("size, e := VerifySnapshot", 'trialCut("migration.backup"); size, e := VerifySnapshot'),
            ("x := s.Space()", 'trialCut("migration.verified"); x := s.Space()'),
            (
                "return applyMembership(tx, digest)",
                'TrialMark(tx,"migration");return applyMembership(tx, digest)',
            ),
            (
                'if _, err := tx.Exec("INSERT INTO migration_history',
                'trialCut("migration.ddl"); if _, err := tx.Exec("INSERT INTO migration_history',
            ),
            (
                'if _, err := tx.Exec("UPDATE settings',
                'trialCut("migration.ledger"); if _, err := tx.Exec("UPDATE settings',
            ),
        ),
    )
    operations = api / "operations.go"
    yield (
        operations,
        transform(
            operations.read_text(),
            ('if submission != "" {', 'catalog.TrialMark(tx, "intent"); if submission != "" {'),
        ),
    )


@contextlib.contextmanager
def build(binary):
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-cuts-") as scratch:
        td = Path(scratch)
        changes = {}
        for source, code in replacements():
            dest = td / source.name
            assert not dest.exists()
            dest.write_text(code)
            changes[str(source.resolve())] = str(dest.absolute())
        overlay = td / "overlay.json"
        overlay.write_text(json.dumps({"Replace": changes}))
        fd, name = tempfile.mkstemp(prefix="lite-compute-dev-cuts-", dir=binary.parent)
        os.close(fd)
        patched = Path(name)
        try:
            subprocess.run(
                [
                    "go",
                    "build",
                    "-mod=readonly",
                    "-trimpath",
                    "-buildvcs=false",
                    "-overlay",
                    str(overlay),
                    "-o",
                    name,
                    "./cmd/litecompute",
                ],
                check=True,
            )
            yield patched
        finally:
            patched.unlink(missing_ok=True)


if __name__ == "__main__":
    executable = Path(sys.argv[1]).resolve(strict=True)
    with build(executable) as alternate:
        subprocess.run(
            [sys.executable, "-B", "tests/contract/migration.py", str(executable), str(alternate)],
            check=True,
        )
        subprocess.run(
            [sys.executable, "-B", "tests/contract/snapshot_cuts.py", str(executable), str(alternate)],
            check=True,
        )
        subprocess.run(
            [sys.executable, "-B", "tests/contract/interruption.py", str(executable), str(alternate)],
            check=True,
        )
