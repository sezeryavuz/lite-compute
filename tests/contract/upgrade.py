# SPDX-License-Identifier: Apache-2.0
"""A two-build drill. Both executables must be reviewed independently."""

import sys
import tempfile
from pathlib import Path

from aggregate_grants import study
from client import Client, service
from comparisons import welch
from domain import col, source
from motion import raw, recipe, schema
from transform import assay, assay_schema, clean


def again(c, r):
    path = "/runs/" + r["id"] + "/replays"
    _, header = c.call("POST", path + "/preview")
    return c.wait(c.post(path, match=header["ETag"]))


def check(c, runs, versions):
    for v in versions:
        assert c.get("/versions/" + v["id"]) == v
    for r in runs:
        assert c.get("/runs/" + r["id"]) == r


def trial(data, older, candidate):
    with service(data, executable=older) as (host, code, _):
        c = Client(host, code)
        a = c.upload(c.dataset("Motion"), raw, schema)
        original = c.upload(c.dataset("Assay"), assay, assay_schema())
        b = c.transform(original, clean)
        assert "implementation" not in original["table"]["quality"]
        versions = [a, original, b]
        ar, br = c.fit(a, recipe), c.fit(b, welch)
        v, chi = study(c)
        old_tail = source(c, [(200,)], [col("value", "int64", unit="1")])
        tail_run = c.fit(
            old_tail,
            dict(
                method="distribution@1.0.0",
                distribution="pois",
                parameters={"mean": 1},
                operation="survival",
                response="value",
                floatReview=True,
            ),
        )
        tail_file = c.export(tail_run)
        versions.extend([v, old_tail])
        runs = [ar, br, chi, tail_run]
        archived = c.export(br)
        compact = c.export(chi, "recipe")
        full = c.export(chi)
    with service(data, False, executable=candidate) as (host, code, _):
        c = Client(host, code)
        check(c, runs, versions)
        assert c.export(br) == archived
        assert c.export(chi, "recipe") == compact and c.export(chi) == full
        assert c.export(tail_run) == tail_file
        c.replay(old_tail, tail_file, bad="BLOCKED")
        response = c.post("/runs/" + tail_run["id"] + "/replays/preview", expected=422)
        assert response["error"]["code"] == "BLOCKED"
        revised = c.replay(v, full, expected="different")["verification"]
        assert revised["first"] == "parser"
        assert set(revised["differences"]) == {"parser", "method", "environment", "summary"}
        assert c.replay(v, compact, expected="different")["verification"] == revised
        same = again(c, ar)
        assert same["verification"]["state"] == "exact match"
        assert same["verification"]["environmentChanged"]
        assert same["result"]["hashes"] == ar["result"]["hashes"]
        current = again(c, br)
        evidence = current["verification"]
        assert evidence["state"] == "different" and evidence["first"] == "parser"
        assert set(evidence["differences"]) >= {"parser", "method", "transform", "environment"}
        assert current["result"]["estimates"]["estimate"] == 2
        assert current["result"]["hashes"]["typed"] == br["result"]["hashes"]["typed"]
        assert current["environment"]["recomputedInputs"] is True
        repeated = again(c, current)
        assert repeated["verification"]["state"] == "exact match"
        check(c, runs, versions)
    with service(data, False, executable=older) as (host, code, _):
        c = Client(host, code)
        check(c, runs, versions)
        assert c.export(br) == archived
        assert c.export(chi, "recipe") == compact and c.export(chi) == full
        for r in runs:
            assert again(c, r)["verification"]["state"] == "exact match"
    print("Two builds, original records preserved, change to reader disclosed, rollback replays exact")


if __name__ == "__main__":
    old, new = [Path(arg).resolve(strict=True) for arg in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-upgrade-") as root:
        trial(Path(root) / "library", old, new)
