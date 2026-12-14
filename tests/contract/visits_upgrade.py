"""Upgrade and restore a synthetic library across the paired comparison change."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
import study_identity as pins
import visit_examples as ex
from client import Client, service, sha
from compare_visits import verify_contract
from host_client import check, migrated, primary
from stages import versions
from update_pair import check_layers
from upgrade import admin, again

prior = dict(
    parser=pins.pre_visit_reader, transform=pins.pre_visit_preparation, analysis=pins.pre_visit_analysis
)


def assert_identity(case, previous, updated):
    assert previous["environment"]["implementations"] == prior
    assert updated["environment"]["implementations"] == versions()
    assert previous["environment"]["build"] != updated["environment"]["build"]
    # The archived full-layer references come from the Apple silicon build.
    # Use the independent numeric checks and exact relative deltas everywhere.
    for original, run in ((True, previous), (False, updated)):
        env = run["environment"]
        if (env["os"], env["arch"]) == ("darwin", "arm64"):
            assert run["result"]["hashes"] == pins.mac_layers(case, prior_visits=original)
    assert previous["result"]["counts"] == updated["result"]["counts"]


def verify_visits(c, source, runs, archives, changed):
    if changed:
        verify_contract(c, *runs)
    else:
        assert ex.records(c.get(ex.endpoint(*runs))["rowChanges"]) == ex.positional
    for version, r, bundle in zip(source, runs, archives, strict=True):
        assert c.get("/versions/" + version["id"]) == version
        assert c.get("/runs/" + r["id"]) == r
        assert c.export(r) == bundle
        observed = c.replay(version, bundle, expected="different" if changed else "exact match")
        assert observed["result"]["estimates"] == r["result"]["estimates"]
        assert observed["result"]["counts"] == r["result"]["counts"]
        before, after = [x["result"]["hashes"] for x in (r, observed)]
        assert len(before) == len(after) == 27 and set(before) == set(after)
        assert {k for k in before if before[k] != after[k]} == (
            {"method", "parser"} if changed else set()
        )
        report = observed["verification"]
        assert report["first"] == ("parser" if changed else "")
        assert report["differences"] == (["parser", "method", "environment"] if changed else [])
        assert report["environmentChanged"] is changed
        if changed:
            assert observed["environment"]["recomputedInputs"] is True
            assert observed["environment"]["implementations"] == versions()
        repeated = again(c, observed)
        assert repeated["verification"]["cache"] is False
        assert repeated["verification"]["state"] == "exact match"
        assert repeated["result"]["hashes"] == after
        assert c.get("/runs/" + r["id"]) == r


def drill(base, old, new):
    data, snapshot, controls, restored = [
        base / name for name in ("library", "backup", "controls", "prior")
    ]
    assert versions() == dict(parser=pins.reader, transform=pins.new_preparation, analysis=pins.current)
    with service(data, executable=old) as (host, code, _):
        c = Client(host, code)
        items = primary(c)
        source, runs = ex.visits_study(c)
        assert all(r["environment"]["implementations"] == prior for r in runs)
        archives = [c.export(r) for r in runs]
        extra = c.dataset("Withdraw after backup")
        print("Saved Motion, Assay, Factorial and two paired runs with the earlier build")
    digest = admin(old, base, "backup", "--data", data, "--out", snapshot)
    assert sha((snapshot / "index.json").read_bytes()) == digest
    counts = [
        int(admin(exe, base, "verify-backup", "--from", snapshot, "--sha256", digest))
        for exe in (old, new)
    ]
    assert counts[0] == counts[1] > 0
    change = admin(new, base, "migrate", "--data", data, "--out", base / "unused")
    assert json.loads(change) == dict(schema=2, applied=False, previous=2)
    assert not (base / "unused").exists()
    with service(data, False, executable=new) as (host, code, _):
        c = Client(host, code)
        assert c.get("/settings/providers")["connected"] is False
        reports = migrated(c, items, inspect_layers=assert_identity)
        check_layers(reports)
        print("Retained calculation hashes", [reports[k]["retained"] for k in "ABC"], "of 27")
        verify_visits(c, source, runs, archives, True)
        c.post("/datasets/" + extra + "/revoke")
    policy = admin(new, base, "controls", "--data", data, "--out", controls)
    admin(
        old,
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
        policy,
    )
    with service(restored, False, executable=old) as (host, code, _):
        c = Client(host, code)
        c.get("/datasets/" + extra + "/versions", expected=404)
        check(c, items, True)
        verify_visits(c, source, runs, archives, False)
    print("Restored five prior runs, exact replays and withdrawal after verifying", counts[0], "bytes")


if __name__ == "__main__":
    older, updated = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert not older.samefile(updated)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-visit-upgrade-") as tmp:
        drill(Path(tmp), older, updated)
