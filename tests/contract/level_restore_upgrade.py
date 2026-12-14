"""A paired rollback recovers old bytes. Review from the corrected build before reuse."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
import time
from pathlib import Path

from client import Client, service, sha
from domain import close, independent, method_id
from numeric_levels import average, sample, summary, zeroes
from recovery import check_pause, later_window
from upgrade import admin, again, recheck_reader

recipe = dict(method=method_id("wilson"), response="x", event="0.0", design=independent)


def snapshot(base, root, exe, label):
    folder = base / label
    index = admin(exe, base, "backup", "--data", root, "--out", folder)
    assert index == sha((folder / "index.json").read_bytes())
    opts = ["--from", folder, "--sha256", index]
    assert int(admin(exe, base, "verify-backup", *opts)) > 0
    return opts


def held(c, original):
    path = "/runs/" + original["id"]
    assert c.get(path) == dict(original, reviewLevels=True)
    assert c.post(path + "/replays/preview", expected=422)["error"]["code"] == "LEVEL_REVIEW"
    assert (
        c.post(path + "/exports/preview", dict(mode="receipt", audience="lab"), expected=422)["error"][
            "code"
        ]
        == "LEVEL_REVIEW"
    )


def check_restored(host, code, token, until, withdrawn, v):
    c = Client(host, code)
    check_pause(c, until)
    c.get("/versions/" + withdrawn["id"], expected=404)
    path = "/versions/" + v["id"]
    assert c.get(path) == v
    Client(host, bearer=token).get(path, expected=401)
    return c


def trial(base, old, new):
    active, restored, rollback, controls = (
        base / name for name in ("active", "restored", "rollback", "controls")
    )
    with service(active, executable=old) as (host, code, _):
        c = Client(host, code)
        v = zeroes(c)
        r = c.fit(v, recipe)
        assert r["result"]["estimates"]["events"] == 2
        close(r["result"]["estimates"]["estimate"], 1 / 2)
        obsolete = c.export(r)
        assert obsolete[0]["source-01.csv"] == sample
        withdrawn = zeroes(c)
        token = c.post(
            "/clients",
            dict(grants=["data:read"], datasets=[v["dataset"]], expires=int(time.time()) + 600),
        )["token"]
        assert Client(host, bearer=token).get("/versions/" + v["id"]) == v
    before = snapshot(base, active, old, "before")
    assert int(admin(new, base, "verify-backup", *before)) > 0
    with service(active, False, executable=new) as (host, code, _):
        c = Client(host, code)
        held(c, r)
        c.replay(v, obsolete, bad="LEVEL_REVIEW")
        updated = c.fit(v, recipe)
        assert updated["result"]["estimates"]["events"] == 4
        close(updated["result"]["estimates"]["estimate"], 1)
        fresh = recheck_reader(c, v, updated)
        grouped = c.fit(v, summary)
        average(grouped)
        c.post("/datasets/" + withdrawn["dataset"] + "/revoke")
    after = snapshot(base, active, new, "after")
    until = later_window(active)
    guard = admin(new, base, "controls", "--data", active, "--out", controls)
    assert guard == sha(controls.read_bytes())
    policy = ["--controls", controls, "--controls-sha256", guard]
    for exe, dst, archive in ((new, restored, after), (old, rollback, before)):
        admin(exe, base, "restore", "--data", dst, *archive, *policy)
        with service(dst, False, executable=exe) as (host, code, _):
            c = check_restored(host, code, token, until, withdrawn, v)
            if exe == new:
                held(c, r)
                assert c.get("/runs/" + grouped["id"]) == grouped
                assert c.get("/jobs/" + updated["job"])["numericLevels"] == "equal-zero@1"
                replay = again(c, fresh)
                assert (
                    replay["verification"]["state"] == "exact match"
                    and not replay["verification"]["cache"]
                )
                assert replay["result"]["hashes"] == fresh["result"]["hashes"]
            else:
                # Check only the historical record. This build predates the warning.
                assert c.get("/runs/" + r["id"]) == r
                c.get("/runs/" + updated["id"], expected=404)
    with service(rollback, False, executable=new) as (host, code, _):
        c = check_restored(host, code, token, until, withdrawn, v)
        held(c, r)
        assert c.fit(v, recipe)["result"]["hashes"] == updated["result"]["hashes"]
    with service(active, False, executable=new) as (host, code, _):
        c = Client(host, code)
        held(c, r)
        assert c.get("/runs/" + updated["id"]) == updated
        assert c.get("/runs/" + fresh["id"]) == fresh
    print("Two snapshots, paired restore, prior 2/4 preserved for review, corrected 4/4 reproduced.")
    print("Withdrawal and later provider pause retained. Earlier client grant denied on each restore.")


if __name__ == "__main__":
    old, new = (Path(x).resolve(strict=True) for x in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-level-restore-") as folder:
        trial(Path(folder), old, new)
