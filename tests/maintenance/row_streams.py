"""Exercise the private projection with trusted constants and the locked query engine."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import sys
import tempfile
from contextlib import chdir
from pathlib import Path

import _duckdb as duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
from common import Reject, canonical
from population import project
from row_io import BUFFER, line, matrix


def encoding():
    rows = [
        dict(b=-0.0, a=[None, True, False, 2**63 - 1, math.nextafter(0, 1)]),
        [1, "mV", "α\nβ", "'\\\"\r", "\u2028\u2029", "🤝" * BUFFER],
    ]
    Path("matrix").write_bytes(b"".join(line(item) for item in rows))
    assert list(matrix()) == rows
    for item in rows:
        assert line(item) == canonical(item) + b"\n"
    for invalid in [math.inf, math.nan, -math.inf]:
        try:
            line(dict(value=invalid))
        except ValueError:
            continue
        raise AssertionError("Nonfinite diagnostic accepted")


def projection(db, key, expected):
    source = str(Path("rows.parquet").resolve())
    db.execute(
        "CREATE TABLE measurements(ordinal BIGINT, ancestry VARCHAR, f0 VARCHAR, f1 BIGINT, f2 BIGINT)"
    )
    db.executemany(
        "INSERT INTO measurements VALUES (?,?,?,?,?)",
        [
            (n, "{}", ident, n, n**2 if n != 2 else None)
            for n, ident in enumerate(["canary-A", key, "canary-C", "canary-D"], 1)
        ],
    )
    db.execute("COPY measurements TO ? (FORMAT PARQUET)", [source])
    db.execute("SET allowed_paths = ?", [[source]])
    db.execute("SET enable_external_access=false")
    rows = [[n, str(n**2), str(n)] for n in (1, 3, 4)]
    encoded = b"".join(canonical(r) + b"\n" for r in rows)
    q = dict(
        action="run",
        schema=dict(
            columns=[
                dict(id="sample", type="id"),
                dict(id="x", type="int64", unit="1"),
                dict(id="y", type="int64", unit="mV"),
            ]
        ),
        limits=dict(x=12, cells=36, scratch=2 * len(encoded)),
        recipe=dict(
            method="linear@1.0.3",
            response="y",
            predictors=["x"],
            floatReview=True,
            missing="complete_cases",
            design=dict(kind="independent", unitKey="sample", independent=True, allocation="specimen"),
        ),
    )
    if expected:
        for action in ("preview", "run"):
            try:
                project(dict(q, action=action), db, source)
            except Reject as exc:
                assert exc.error["code"] == expected and not Path("matrix").exists()
                continue
            raise AssertionError("Key checks missed an excluded row")
        return
    result = project(q, db, source)["result"]
    assert result["counts"] == dict(total=4, selected=4, used=3)
    assert Path("matrix").read_bytes() == encoded and list(matrix()) == rows
    assert Path("membership").read_bytes() == bytes([15, 13])
    header = Path("population.json").read_bytes()
    assert b"canary" not in header
    assert json.loads(header)["ids"] == ["y", "x"]
    q["limits"]["scratch"] -= 1
    try:
        project(q, db, source)
    except Reject as exc:
        assert exc.error["code"] == "SCRATCH"
        assert Path("matrix").stat().st_size < len(encoded)
        return
    raise AssertionError("Scratch ceiling ignored")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-lines-") as tmp, chdir(tmp):
        encoding()
    for value, error in [("canary-B", None), ("canary-A", "REPEATED_UNIT"), (None, "UNIT_KEY")]:
        with tempfile.TemporaryDirectory(prefix="lite-compute-dev-projection-") as tmp, chdir(tmp):
            with duckdb.connect(
                config={
                    "threads": "1",
                    "autoinstall_known_extensions": "false",
                    "autoload_known_extensions": "false",
                }
            ) as db:
                projection(db, value, error)
    print("Canonical lines, masked keys, omitted identifiers and exact write cap checked")
