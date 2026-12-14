"""Read and restore saved sub-micro measurements across the display correction."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
import study_identity as pins
from client import Client, service, sha
from formats import scaled_data, scaled_reads
from host_client import check, migrated, primary
from stages import versions
from update_pair import check_layers
from upgrade import admin, again

prior = dict(
    parser=pins.pre_decimal_reader,
    transform=pins.pre_decimal_preparation,
    analysis=pins.pre_decimal_analysis,
)


def assert_layers(name, before, after):
    assert before["environment"]["implementations"] == prior
    assert after["environment"]["implementations"] == versions()
    assert before["environment"]["build"] != after["environment"]["build"]
    for old, run in [(True, before), (False, after)]:
        env = run["environment"]
        if (env["os"], env["arch"]) == ("darwin", "arm64"):
            assert run["result"]["hashes"] == pins.mac_layers(name, prior_decimals=old)


def held(c, source, runs):
    routes = ["/versions/" + v["id"] + "/records" for v in source]
    routes.append("/runs/" + runs[0]["id"] + "/compare?with=" + runs[1]["id"])
    for path in routes:
        assert c.get(path, expected=503)["error"]["code"] == "INVALID_WORKER_RESULT"


def inspect(c, source, runs, bundles, changed):
    for v, run, bundle in zip(source, runs, bundles, strict=True):
        assert c.get("/versions/" + v["id"]) == v
        assert c.get("/runs/" + run["id"]) == run
        assert c.export(run) == bundle
        fresh = c.replay(v, bundle, expected="different" if changed else "exact match")
        report = fresh["verification"]
        assert report["differences"] == (["parser", "method", "environment"] if changed else [])
        assert report["first"] == ("parser" if changed else "")
        old, new = run["result"]["hashes"], fresh["result"]["hashes"]
        assert len(old) == 27 and old.keys() == new.keys()
        assert {k for k in old if old[k] != new[k]} == ({"parser", "method"} if changed else set())
        assert fresh["result"]["estimates"] == run["result"]["estimates"]
        repeat = again(c, fresh)
        assert (
            repeat["verification"]["state"] == "exact match" and repeat["verification"]["cache"] is False
        )
        assert repeat["result"]["hashes"] == new


def trial(base, old, new):
    root, backup, controls, restored = [
        base / name for name in ("data", "backup", "controls", "restored")
    ]
    assert versions() == dict(parser=pins.reader, transform=pins.new_preparation, analysis=pins.current)
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        source, runs = scaled_data(c)
        assert all(r["environment"]["implementations"] == prior for r in runs)
        bundles = [c.export(r) for r in runs]
        held(c, source, runs)
        items = primary(c)
        withdrawn = c.dataset("Withdraw after backup")
    print("Reproduced both record failures and the comparison failure before update")
    digest = admin(old, base, "backup", "--data", root, "--out", backup)
    assert sha((backup / "index.json").read_bytes()) == digest
    sizes = [
        int(admin(exe, base, "verify-backup", "--from", backup, "--sha256", digest)) for exe in (old, new)
    ]
    assert sizes[0] == sizes[1] > 0
    assert json.loads(admin(new, base, "migrate", "--data", root, "--out", base / "unused")) == dict(
        schema=2, previous=2, applied=False
    )
    assert not (base / "unused").exists()
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        scaled_reads(c, source, runs)
        inspect(c, source, runs, bundles, True)
        report = migrated(c, items, inspect_layers=assert_layers)
        check_layers(report)
        print("Retained hash counts", [report[k]["retained"] for k in "ABC"], "of 27")
        c.post("/datasets/" + withdrawn + "/revoke")
    policy = admin(new, base, "controls", "--data", root, "--out", controls)
    admin(
        old,
        base,
        "restore",
        "--data",
        restored,
        "--from",
        backup,
        "--sha256",
        digest,
        "--controls",
        controls,
        "--controls-sha256",
        policy,
    )
    with service(restored, False, executable=old) as (host, code, _):
        c = Client(host, code)
        c.get("/datasets/" + withdrawn + "/versions", expected=404)
        check(c, items, True)
        inspect(c, source, runs, bundles, False)
        held(c, source, runs)
    print(
        "Restored all five previous runs, exact replay, withdrawal and the old display limitation",
        sizes[0],
        "verified bytes",
    )


if __name__ == "__main__":
    first, last = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    assert not first.samefile(last)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-decimal-") as tmp:
        trial(Path(tmp), first, last)
