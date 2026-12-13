"""Exercise two offline builds, a real GiB of uploads and independent rehashing."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "contract"))
from client import service, sha
from host_client import Client, check, migrated, primary
from sample import Sample, allocated, usage

now = time.monotonic
gib = 2**30


def padding(c):
    d = c.dataset("One GiB of synthetic calibration notes")
    schema = {"format": "csv", "columns": [{"name": "note", "id": "note", "type": "text"}]}
    sources = []
    for i in range(8):
        token = f"line {i:02d} ".encode()
        record = (token * 4096)[:32767] + b"\n"
        data = b"note\n" + record[5:] + record * 4095
        assert len(data) == 128 * 2**20
        version = c.upload(d, data, schema)
        assert version["table"]["rows"] == 4096 and version["raw"]["sha256"] == sha(data)
        sources.append((version["id"], sha(data), version["table"]["typed"]))
    return sources


def run(folder, old, new):
    primary_dir = folder / "library"
    saved = folder / "snapshot"
    latest = folder / "controls"
    restored = folder / "rollback"
    assert shutil.disk_usage(folder).free >= 6 * gib
    result = {"free": shutil.disk_usage(folder).free}
    seconds = {}

    def cmd(exe, *args):
        p = subprocess.run(
            [exe, *args],
            env={"PATH": "/usr/bin:/bin", "HOME": str(folder)},
            capture_output=True,
            text=True,
            timeout=600,
        )
        assert p.returncode == 0, (args[0], p.returncode)
        return p.stdout.strip()

    begin = now()
    with service(primary_dir, profile="laptop", executable=old) as (host, code, proc):
        with Sample(proc.pid, primary_dir) as s:
            c = Client(host, code)
            refs = primary(c, historical=True)
            sources = padding(c)
            recording = c.get("/storage")
            result["prior"] = c.get("/runs/" + refs["A"]["run"])["environment"]["build"]
            result["sourceBytes"] = 8 * 128 * 2**20
            result["saved"] = recording["usage"]["saved"]
            assert result["saved"] >= gib
            # A subsequent withdrawal must also be observed by the older build.
            spare = c.dataset("Withdrawal rehearsal")
            initial = now()
        result["peak"] = s.peak
    seconds["prepare"] = initial - begin
    t = now()
    digest = cmd(old, "backup", "--data", primary_dir, "--out", saved)
    seconds["backup"] = now() - t
    t = now()
    count = int(cmd(new, "verify-backup", "--from", saved, "--sha256", digest))
    assert count > gib
    seconds["verify"] = now() - t
    t = now()
    raw = (saved / "index.json").read_bytes()
    assert sha(raw) == digest
    index = json.loads(raw)
    total = 0
    for obj in [index["catalogue"], *index["objects"]]:
        path = (
            saved / "objects" / obj["id"] if obj is not index["catalogue"] else saved / "catalog.sqlite"
        )
        total += path.stat().st_size
        with path.open("rb") as file:
            assert hashlib.file_digest(file, "sha256").hexdigest() == obj["sha256"]
    assert count == total
    result.update(verifiedBytes=count, snapshotBytes=allocated(saved)["total"])
    seconds["independentRead"] = now() - t
    seconds["backupAndChecks"] = now() - initial

    def validate(c, newer=False):
        assert recording["limits"] == c.get("/storage")["limits"]
        assert c.get("/settings/providers")["connected"] is False
        for vid, original, typed in sources:
            v = c.get("/versions/" + vid)
            assert v["raw"]["sha256"] == original and v["table"]["typed"] == typed
        return migrated(c, refs) if newer else check(c, refs, True)

    start = now()
    change = json.loads(cmd(new, "migrate", "--data", primary_dir, "--out", folder / "migration"))
    assert change["schema"] == 2
    result["migrated"] = change["applied"]
    seconds["migration"] = now() - start
    with service(primary_dir, False, executable=new) as (host, code, _):
        seconds["updateToReady"] = now() - initial
        c = Client(host, code)
        result["candidate"] = c.get(
            "/runs/"
            + c.fit(
                c.get("/versions/" + refs["A"]["version"]), c.get("/runs/" + refs["A"]["run"])["recipe"]
            )["id"]
        )["environment"]["build"]
        assert result["candidate"] != result["prior"]
        result["updatedReplays"] = validate(c, True)
        assert spare in [x["id"] for x in c.get("/datasets")["items"]]
        c.post("/datasets/" + spare + "/revoke")
        rollback = now()
    control = cmd(new, "controls", "--data", primary_dir, "--out", latest)
    cmd(
        old,
        "restore",
        "--data",
        restored,
        "--from",
        saved,
        "--sha256",
        digest,
        "--controls",
        latest,
        "--controls-sha256",
        control,
    )
    with service(restored, False, executable=old) as (host, code, _):
        seconds["rollbackToReady"] = now() - rollback
        c = Client(host, code)
        assert spare not in [x["id"] for x in c.get("/datasets")["items"]]
        result["restoredReplays"] = validate(c)
    seconds["updateAndRollback"] = now() - initial
    result["seconds"] = {k: round(v, 6) for k, v in seconds.items()}
    result["cpuSeconds"], result["processHighWater"] = usage()
    result["versionChecks"] = len(sources) + len(refs)
    result["withdrawalPreserved"] = True
    print(json.dumps(result, separators=(",", ":")), flush=True)
    assert seconds["backupAndChecks"] <= 600 and seconds["updateAndRollback"] <= 1800


if __name__ == "__main__":
    old, new = [str(Path(s).resolve(strict=True)) for s in sys.argv[1:]]
    assert not os.path.samefile(old, new)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-admin-") as path:
        run(Path(path), old, new)
