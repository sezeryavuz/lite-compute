# SPDX-License-Identifier: Apache-2.0
"""A two-build drill. Both executables must be reviewed independently."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from aggregate_grants import study
from client import Client, service, sha
from comparisons import welch
from domain import col, source
from motion import raw, recipe, schema
from recovery import check_pause, later_window
from transform import assay, assay_schema, clean


def admin(exe, base, *args, ok=True):
    p = subprocess.run(
        [exe, *args],
        env={"PATH": "/usr/bin:/bin", "HOME": str(base)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (p.returncode == 0) == ok, (args[0], p.returncode)
    return p.stdout.strip()


def migrate(data, older, candidate):
    base = data.parent
    snap = base / "migration-backup"
    args = ["migrate", "--data", data, "--out", snap]
    admin(candidate, base, "backup", "--data", data, "--out", base / "implicit", ok=False)
    result = json.loads(admin(candidate, base, *args))
    assert result["applied"] and (result["previous"], result["schema"]) == (1, 2)
    digest = result["snapshot"]
    assert digest == sha((snap / "index.json").read_bytes())
    for exe in [older, candidate]:
        assert (
            int(admin(exe, base, "verify-backup", "--from", snap, "--sha256", digest))
            == result["verifiedBytes"]
        )
    assert json.loads(admin(candidate, base, *args)) == dict(applied=False, previous=2, schema=2)
    # Both directions must fail closed on a mismatched format.
    admin(older, base, "backup", "--data", data, "--out", base / "incompatible", ok=False)
    return snap, digest


def again(c, r):
    path = "/runs/" + r["id"] + "/replays"
    _, header = c.call("POST", path + "/preview")
    return c.wait(c.post(path, match=header["ETag"]))


def recheck_reader(c, original, run):
    """Only the CSV reader and disclosure of input reconstruction may change."""
    from client import sha
    from stages import versions

    current = versions()
    saved = original["table"]["quality"]["implementation"]
    assert saved != current["parser"]

    def binding(reader):
        return sha(json.dumps([["csv", reader]], separators=(",", ":")).encode())

    before = run["result"]["hashes"]
    assert len(before) == 27 and before["parser"] == binding(saved)
    fresh = again(c, run)
    report = fresh["verification"]
    assert report["cache"] is False and report["state"] == "different"
    assert report["first"] == "parser" and report["differences"] == ["parser", "environment"], report[
        "differences"
    ]
    assert fresh["environment"] == dict(run["environment"], recomputedInputs=True)
    assert fresh["result"]["hashes"] == dict(before, parser=binding(current["parser"]))
    assert fresh["result"]["estimates"] == run["result"]["estimates"]
    assert c.get("/runs/" + run["id"]) == run
    same = again(c, fresh)
    assert same["verification"]["state"] == "exact match" and same["verification"]["cache"] is False
    assert same["result"]["hashes"] == fresh["result"]["hashes"]
    print("Prior CSV binding, parser first, 26 other digests intact, then exact reconstruction")
    return fresh


def check(c, runs, versions, *, review=False):
    for v in versions:
        assert c.get("/versions/" + v["id"]) == v
    for r in runs:
        marked = review and r["recipe"]["method"] in ("welch@1.0.0", "chi_square@1.0.0")
        assert c.get("/runs/" + r["id"]) == (dict(r, reviewSampling=True) if marked else r)


def trial(data, older, candidate):
    with service(data, executable=older) as (host, code, _):
        c = Client(host, code)
        a = c.upload(c.dataset("Motion"), raw, schema)
        original = c.upload(c.dataset("Assay"), assay, assay_schema())
        b = c.transform(original, clean)
        assert "implementation" not in original["table"]["quality"]
        versions = [a, original, b]
        ar, br = c.fit(a, recipe), c.fit(b, dict(welch, method="welch@1.0.0"))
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
        spare = c.dataset("Withdrawal across rollback")
        admin(
            candidate, data.parent, "migrate", "--data", data, "--out", data.parent / "locked", ok=False
        )
    snapshot, digest = migrate(data, older, candidate)
    with service(data, False, executable=candidate) as (host, code, _):
        c = Client(host, code)
        check(c, runs, versions, review=True)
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
        c.replay(b, archived, bad="BLOCKED")
        assert (
            c.post("/runs/" + br["id"] + "/replays/preview", expected=422)["error"]["code"] == "BLOCKED"
        )
        # An explicit request for a new method begins a separate run.
        assert welch["method"] != br["recipe"]["method"]
        current = c.fit(b, welch)
        assert current["id"] != br["id"]
        assert current["result"]["estimates"]["estimate"] == 2
        assert current["result"]["hashes"]["typed"] == br["result"]["hashes"]["typed"]
        assert current["recipe"]["method"] == welch["method"]
        repeated = again(c, current)
        assert repeated["verification"]["state"] == "different"
        assert repeated["verification"]["first"] == "parser"
        assert set(repeated["verification"]["differences"]) >= {"parser", "transform", "environment"}
        assert repeated["environment"]["recomputedInputs"] is True
        assert again(c, repeated)["verification"]["state"] == "exact match"
        check(c, runs, versions, review=True)
        c.post("/datasets/" + spare + "/revoke")
    base = data.parent
    restored = base / "prior"
    controls = base / "controls"
    until = later_window(data)
    guard = admin(candidate, base, "controls", "--data", data, "--out", controls)
    admin(
        older,
        base,
        "restore",
        "--data",
        restored,
        "--from",
        snapshot,
        "--sha256",
        digest,
        "--controls",
        controls,
        "--controls-sha256",
        guard,
    )
    with service(restored, False, executable=older) as (host, code, _):
        c = Client(host, code)
        check_pause(c, until)
        check(c, runs, versions)
        assert c.export(br) == archived
        assert c.export(chi, "recipe") == compact and c.export(chi) == full
        c.get("/datasets/" + spare + "/versions", expected=404)
        for r in runs:
            assert again(c, r)["verification"]["state"] == "exact match"
    with service(data, False, executable=candidate) as (host, code, _):
        c = Client(host, code)
        check(c, [current, repeated], versions)
        assert c.get("/runs/" + current["id"] + "/membership?kind=missing")["items"] == [4, 9]
    print(
        "Two builds, old records preserved, reader change disclosed, rollback replays exact, newer library retained"
    )


if __name__ == "__main__":
    old, new = [Path(arg).resolve(strict=True) for arg in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-upgrade-") as root:
        trial(Path(root) / "library", old, new)
