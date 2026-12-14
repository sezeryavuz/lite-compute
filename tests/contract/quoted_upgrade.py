"""Replay one multiline calculation across a reader update, restart and restore."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from ancestry import rows
from client import Client, service, sha
from formats import col
from upgrade import admin, again, check

fields = [col("n", "int64", unit="1"), col("note", "text")]
schema = dict(format="csv", columns=fields)
header = b"n,note\r\n"
first = b"1,single\r\n"
second = b'2,"one\r\ntwo"\r\n'
third = b'3,"one\ntwo"\r\n'
raw = header + first + second + third
earliest = header + second + first + third
criteria = dict(
    method="norm@1.0.0", x="n", floatReview=True, where=[dict(column="note", op="eq", value="one\r\ntwo")]
)


def exact(c, run):
    same = again(c, run)
    assert same["verification"]["state"] == "exact match"
    assert same["verification"]["cache"] is False
    assert same["result"]["hashes"] == run["result"]["hashes"]


def trial(base, old, new):
    primary, backup, controls, separate = (
        base / key for key in ("active", "saved", "controls", "restored")
    )
    with service(primary, executable=old) as (host, code, _):
        c = Client(host, code)
        d = c.dataset("Line ending preservation")
        v = c.upload(d, raw, schema)
        c.upload(d, earliest, schema, bad="TABLE")
        run = c.fit(v, criteria)
        result = run["result"]
        assert result["estimates"]["value"] == 2
        assert result["counts"] == dict(total=3, selected=1, used=1)
        before = c.export(run)
        assert before[0]["source-01.csv"] == raw
        exact(c, run)
        withdraw = c.dataset("Rollback exclusion")

    digest = admin(old, base, "backup", "--data", primary, "--out", backup)
    assert digest == sha((backup / "index.json").read_bytes())
    assert int(admin(new, base, "verify-backup", "--from", backup, "--sha256", digest)) > 0

    with service(primary, False, executable=new) as (host, code, _):
        c = Client(host, code)
        check(c, [run], [v])
        replay = again(c, run)
        review = replay["verification"]
        other = replay["result"]
        assert review["first"] == "parser" and review["state"] == "different" and not review["cache"]
        assert set(review["differences"]) == {"parser", "method", "environment"}, review["differences"]
        assert result["estimates"] == other["estimates"] and result["counts"] == other["counts"]
        prior, current = result["hashes"], other["hashes"]
        assert len(prior) == len(current) == 27
        assert {key for key in prior if prior[key] != current[key]} == {"method", "parser"}
        assert c.replay(v, before, expected="different")["verification"] == review
        exact(c, replay)
        reordered = c.upload(d, earliest, schema, parent=v["id"])
        page = rows(c, reordered)["items"]
        assert [r["span"] for r in page] == [[2, 3], [4, 4], [5, 6]]
        assert page[0]["values"] == ["2", "one\r\ntwo"]
        moved = c.fit(reordered, criteria)
        assert moved["result"]["estimates"] == result["estimates"]
        assert moved["result"]["hashes"]["typed"] != prior["typed"]
        assert moved["result"]["hashes"]["used"] != prior["used"]
        c.post("/datasets/" + withdraw + "/revoke")
        check(c, [run], [v])
    guard = admin(new, base, "controls", "--data", primary, "--out", controls)
    admin(
        old,
        base,
        "restore",
        "--data",
        separate,
        "--from",
        backup,
        "--sha256",
        digest,
        "--controls",
        controls,
        "--controls-sha256",
        guard,
    )
    with service(separate, False, executable=old) as (host, code, _):
        c = Client(host, code)
        c.get("/datasets/" + withdraw + "/versions", expected=404)
        check(c, [run], [v])
        assert c.export(run) == before
        exact(c, run)
    with service(primary, False, executable=new) as (host, code, _):
        c = Client(host, code)
        check(c, [run, replay, moved], [v, reordered])
        exact(c, moved)
    print(
        "Prior parser identified, 25 unchanged digests, position change, withdrawal, restart and restore passed"
    )


if __name__ == "__main__":
    old, new = (Path(x).resolve(strict=True) for x in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-text-") as folder:
        trial(Path(folder), old, new)
