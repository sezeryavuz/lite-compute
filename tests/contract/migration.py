# SPDX-License-Identifier: Apache-2.0
"""Rehearse the catalogue boundary using only disposable libraries and embedded SQL."""

import json
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from client import Client, service, sha
from upgrade import admin

old = "9d715254ff623a4befb31e628ee124a22280df5287c909506cd28363ca4167b4"
change = "da1a121d7381a56482ab33bab17116e1a72f7f22020214e93a58a138878cc380"


def initial(data, limits):
    scripts = Path(__file__).resolve().parents[2] / "migrations"
    sql = (scripts / "001.sql").read_bytes()
    assert sha(sql) == old and sha((scripts / "002.sql").read_bytes()) == change
    data.mkdir(mode=0o700)
    for path in ("objects", "staging", "cache", "scratch", "diagnostics"):
        (data / path).mkdir(mode=0o700)
    with closing(sqlite3.connect(data / "catalog.sqlite")) as db:
        db.executescript(sql.decode())
        db.executemany(
            "INSERT INTO settings VALUES(?,?)",
            [
                ("schema", old.encode()),
                ("library", b"A" * 26),
                ("limits", json.dumps(limits).encode()),
                ("policyVersion", b"1"),
            ],
        )
        db.commit()


def check(data, version):
    with closing(sqlite3.connect(data / "catalog.sqlite")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (version,)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        shape = db.execute("SELECT count(*) FROM sqlite_schema WHERE name='migration_history'").fetchone()
        assert shape == (version - 1,)
        marker = db.execute("SELECT value FROM settings WHERE key='schema'").fetchone()[0].decode()
        if version == 1:
            assert marker == old
        else:
            assert marker == sha(json.dumps([old, change], separators=(",", ":")).encode())
            ids = db.execute(
                "SELECT version,sha256,snapshot FROM migration_history ORDER BY version"
            ).fetchall()
            assert ids[0] == (1, old, "") and ids[1][:2] == (2, change) and len(ids[1][2]) == 64
            assert db.execute(
                "SELECT count(*) FROM events WHERE kind='backup' AND target=?", (ids[1][2],)
            ).fetchone() == (1,)


def rehearse(exe, alternate, root):
    with service(root / "defaults", profile="laptop", executable=exe) as (host, code, _):
        limits = Client(host, code).get("/storage")["limits"]
    limits.update(queue=3, columns=179)
    seed = root / "previous"
    initial(seed, limits)
    check(seed, 1)
    admin(exe, root, "backup", "--data", seed, "--out", root / "implicit", ok=False)
    admin(exe, root, "migrate", "--data", seed, "--out", seed / "nested", ok=False)
    points = ("begin", "backup", "verified", "write", "ddl", "ledger", "commit", "visible")
    for stage in points:
        trial = root / stage
        trial.mkdir()
        path = shutil.copytree(seed, trial / "library")
        args = ["migrate", "--data", path, "--out", trial / "before"]
        p = subprocess.run(
            [alternate, *args],
            capture_output=True,
            timeout=25,
            env={"HOME": str(trial), "PATH": "/usr/bin:/bin", "LC_TRIAL_BOUNDARY": "migration." + stage},
        )
        assert p.returncode == -signal.SIGKILL, (stage, p.returncode)
        check(path, 2 if stage == "visible" else 1)
        retry = ["migrate", "--data", path, "--out", trial / "retry"]
        result = json.loads(admin(exe, root, *retry))
        assert result["applied"] == (stage != "visible")
        if result["applied"]:
            assert sha((trial / "retry" / "index.json").read_bytes()) == result["snapshot"]
        assert not json.loads(admin(exe, root, *retry))["applied"]
        check(path, 2)
        with service(path, False, executable=exe) as (host, code, _):
            assert Client(host, code).get("/storage")["limits"] == limits
    for index, stmt in enumerate(
        (
            "DELETE FROM migration_history WHERE version=1",
            "UPDATE migration_history SET sha256=replace(sha256,'d','a')",
            "UPDATE migration_history SET snapshot=printf('%064d',1) WHERE version=1",
            "UPDATE settings SET value=X'00' WHERE key='schema'",
            "PRAGMA user_version=3",
        )
    ):
        copy = shutil.copytree(path, root / str(index))
        with closing(sqlite3.connect(copy / "catalog.sqlite")) as db:
            db.execute(stmt)
            db.commit()
        admin(exe, root, "migrate", "--data", copy, "--out", root / "invalid", ok=False)
        admin(exe, root, "backup", "--data", copy, "--out", root / "invalid", ok=False)
        assert not (root / "invalid").exists()
    print(
        "Eight interrupted migrations, ordered checksums, version refusals, idempotence and previous limits passed"
    )


if __name__ == "__main__":
    exe, alt = [Path(s).resolve(strict=True) for s in sys.argv[1:]]
    assert alt != exe and alt.name.startswith("lite-compute-dev-cuts-")
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-migrate-") as tmp:
        rehearse(exe, alt, Path(tmp))
