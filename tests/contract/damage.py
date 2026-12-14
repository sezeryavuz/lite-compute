# SPDX-License-Identifier: Apache-2.0
"""Damaged SQLite links must block opening before cleanup can reclaim any bytes."""

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from client import Client, service
from interruption import audit, seed
from motion import raw as source
from motion import schema
from validation import submit, wait_for


def main():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-damage-") as temp:
        folder = Path(temp)
        original = folder / "original"
        s = seed(original)
        audit(original)
        with service(original, fresh=False) as (host, code, _):
            c = Client(host, code)
            c.export(s["run"])
            extra = c.fit(
                s["derived"],
                dict(
                    method="moments@1.0.0", response="level", missing="available_cases", floatReview=True
                ),
            )
            c.headers["X-Parent-Version"] = s["motion"]["id"]
            draft = c.post("/datasets/" + s["motion"]["dataset"] + "/drafts", source)
            del c.headers["X-Parent-Version"]
            pending, _ = submit(c, draft, schema)
            wait_for(c, pending, "succeeded")
            assert c.get("/storage")["healthy"]
        with service(original, fresh=False) as (host, code, _):
            assert Client(host, code).get("/versions/" + s["derived"]["id"]) == s["derived"]
        v = s["motion"]["id"]
        raw = s["motion"]["raw"]
        job = s["run"]["job"]
        cases = [
            ("DELETE FROM parts WHERE record=? AND role='membership'", s["derived"]["id"]),
            ("DELETE FROM parts WHERE record=? AND role='membership'", extra["id"]),
            (
                "UPDATE parts SET object=? WHERE record=? AND role='membership'",
                extra["detail"]["id"],
                extra["id"],
            ),
            ("DELETE FROM parts WHERE record=?", v),
            ("UPDATE parts SET object=? WHERE record=?", s["assay"]["raw"]["id"], v),
            ("UPDATE parts SET role='material' WHERE record=?", v),
            (
                "UPDATE records SET doc=CAST(json_set(CAST(doc AS TEXT),'$.id','bad') AS BLOB) WHERE id=?",
                v,
            ),
            ("DELETE FROM parents WHERE child=?", s["derived"]["id"]),
            ("UPDATE parents SET parent=? WHERE child=?", s["derived"]["id"], s["derived"]["id"]),
            ("DELETE FROM parents WHERE child=?", job),
            (
                "UPDATE records SET doc=CAST(json_set(CAST(doc AS TEXT),'$.run','bad') AS BLOB) WHERE id=?",
                job,
            ),
            (
                "UPDATE records SET doc=CAST(json_set(CAST(doc AS TEXT),'$.state','failed') AS BLOB) WHERE id=?",
                job,
            ),
            (
                "UPDATE records SET doc=CAST(json_set(CAST(doc AS TEXT),'$.result.hashes.diagnostics','bad') AS BLOB) WHERE id=?",
                s["run"]["id"],
            ),
            ("DELETE FROM parents WHERE child IN (SELECT id FROM records WHERE kind='export')",),
            ("UPDATE datasets SET expires=1 WHERE id=?", s["motion"]["dataset"]),
            ("INSERT INTO events VALUES('example','revoked',0,?)", s["motion"]["dataset"]),
            ("INSERT INTO events VALUES('example','deleted',0,?)", s["motion"]["dataset"]),
            (
                "UPDATE records SET doc=CAST(json_remove(CAST(doc AS TEXT),'$.table') AS BLOB) WHERE id=?",
                v,
            ),
            (
                "UPDATE records SET doc=CAST(json_set(CAST(doc AS TEXT),'$.table.schema.format','csv') AS BLOB) WHERE id=?",
                v,
            ),
            (
                "UPDATE records SET doc=CAST(json_remove(CAST(doc AS TEXT),'$.table') AS BLOB) WHERE id=?",
                s["draft"]["id"],
            ),
        ]
        for field, replacement in [
            ("validation.state", "running"),
            ("validation.id", "invalid"),
            ("validation.progress", 0),
            ("validation.schema.format", "tsv"),
            ("parent", s["assay"]["id"]),
        ]:
            cases.append(
                (
                    "UPDATE records SET doc=CAST(json_set(CAST(doc AS TEXT),?,?) AS BLOB) WHERE id=?",
                    "$." + field,
                    replacement,
                    draft["id"],
                )
            )
        layouts = [
            ("CREATE VIEW lab_copy AS SELECT id FROM datasets",),
            ("ALTER TABLE settings ADD COLUMN extra TEXT",),
            ("DROP INDEX descendants",),
            ("CREATE INDEX extra ON datasets(created)",),
            ("CREATE TABLE extension (index_value INTEGER) STRICT",),
            ("CREATE TRIGGER event_hook AFTER INSERT ON events BEGIN SELECT 1; END",),
        ]
        for case, (sql, *values) in enumerate(cases + layouts):
            path = shutil.copytree(original, folder / str(case))
            with closing(sqlite3.connect(path / "catalog.sqlite")) as db:
                affected = db.execute(sql, values).rowcount
                assert affected == (1 if case < len(cases) else -1)
                db.commit()
                # Every mutation here still satisfies SQLite's page and foreign key checks.
                assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
                assert not db.execute("PRAGMA foreign_key_check").fetchall()
            data = path / "objects" / raw["id"]
            os.utime(data, (1, 1))
            expected = set((path / "objects").iterdir())
            result = subprocess.run(
                [sys.argv[1], "serve", "--data", str(path), "--port", "0"],
                env={"PATH": "/usr/bin:/bin", "HOME": temp},
                timeout=10,
                capture_output=True,
            )
            assert (
                result.returncode == 1 and not result.stdout and b"cannot open library" in result.stderr
            ), case
            assert data.is_file() and set((path / "objects").iterdir()) == expected
        print(
            len(cases),
            "damaged reference graphs and",
            len(layouts),
            "unexpected schemas blocked before cleanup",
        )


if __name__ == "__main__":
    main()
