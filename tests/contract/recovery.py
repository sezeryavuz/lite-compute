# SPDX-License-Identifier: Apache-2.0
"""Drained snapshot, independent withdrawals and interrupted restore."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from client import Client, service, sha
from motion import check, raw, recipe, schema


def command(*args, ok=True):
    proc = subprocess.run(
        [sys.argv[1], *args], capture_output=True, text=True, timeout=30, env={"PATH": "/usr/bin:/bin"}
    )
    assert (proc.returncode == 0) == ok, (args[0], proc.returncode, proc.stderr)
    return proc.stdout.strip()


def later_window(lib):
    """Model a post-backup upstream balance on a stopped synthetic library."""
    until = (int(time.time()) + 3 * 86400) * 1000
    window = dict(known=True, remaining=2, perMinute=5, untilMs=until)
    with sqlite3.connect(lib / "catalog.sqlite") as db:
        db.execute("INSERT INTO settings VALUES ('feedback:zenodo',?)", (json.dumps(window).encode(),))
    return until


def check_pause(client, until):
    settings = client.get("/settings/providers")
    assert not settings["connected"]
    assert settings["usage"]["cooldownMs"] == until
    assert settings["earliestMs"]["lookup"] == until


def main(d):
    lib, snapshot, controls = d / "primary", d / "snapshot", d / "controls"
    with service(lib) as (host, code, _):
        a = Client(host, code)
        command("backup", "--data", lib, "--out", snapshot, ok=False)
        v = a.upload(a.dataset("Motion"), raw, schema)
        r = a.fit(v, recipe)
        check(v, r, 0)
        package = a.export(r)
        # The backup will precede both policy changes.
        ids = [a.dataset(title) for title in ("Remove", "Withdraw")]
        other = [a.upload(dataset, raw, schema)["id"] for dataset in ids]
        a.post("/datasets/" + ids[0] + "/drafts", b"DRAFT-ONLY-CANARY")
        grant = a.post(
            "/clients",
            dict(grants=["data:read"], datasets=[v["dataset"]], expires=int(time.time() + 300)),
        )["token"]
        Client(host, bearer=grant).get("/storage", expected=403)
        Client(host, bearer=grant).post("/storage/cleanup/preview", {}, expected=403)
        assert a.get("/storage")["usage"]["versions"] == 3
        p, h = a.call("POST", "/storage/cleanup/preview", {})
        a.post("/storage/cleanup", dict(revision=p["revision"]), match='"invalid"', expected=412)
        assert p == a.post("/storage/cleanup", dict(revision=p["revision"]), match=h["ETag"])
    # Preserve an operator-specific retention policy from a pre-existing library.
    with sqlite3.connect(lib / "catalog.sqlite") as db:
        limits = json.loads(db.execute("SELECT value FROM settings WHERE key='limits'").fetchone()[0])
        limits.update(saved=2**31, draftHours=19, logHours=120)
        db.execute("UPDATE settings SET value=? WHERE key='limits'", (json.dumps(limits).encode(),))
    index = command("backup", "--data", lib, "--out", snapshot)
    assert index == sha((snapshot / "index.json").read_bytes())
    verify = ["verify-backup", "--from", snapshot, "--sha256", index]
    assert int(command(*verify)) > 0
    command(*verify[:-1], "0" * 64, ok=False)
    extra = snapshot / "unlisted"
    extra.touch()
    command(*verify, ok=False)
    extra.unlink()
    linked = snapshot / "objects-link"
    (snapshot / "objects").rename(linked)
    (snapshot / "objects").symlink_to(linked, target_is_directory=True)
    command(*verify, ok=False)
    (snapshot / "objects").unlink()
    linked.rename(snapshot / "objects")
    assert int(command(*verify)) > 0
    assert all(
        b"DRAFT-ONLY-CANARY" not in f.read_bytes() and grant.encode() not in f.read_bytes()
        for f in snapshot.rglob("*")
        if f.is_file()
    )
    command("backup", "--data", lib, "--out", snapshot, ok=False)
    with service(lib, False) as (host, code, _):
        a = Client(host, code)
        assert a.get("/storage")["limits"] == limits
        assert not a.get("/storage")["backupOverdue"]
        p, h = a.call("GET", "/datasets/" + ids[0] + "/deletion-preview")
        removal = {"confirmation": "delete dataset and dependent records", "revision": p["revision"]}
        a.call("DELETE", "/datasets/" + ids[0], removal, match='"invalid"', expected=412)
        a.call("DELETE", "/datasets/" + ids[0], removal, match=h["ETag"])
        a.post("/datasets/" + ids[1] + "/revoke")
        for vid in other:
            a.get("/versions/" + vid, expected=404)
    until = later_window(lib)
    alias = d / "alias"
    alias.symlink_to(lib / "objects", target_is_directory=True)
    for action in ("controls", "backup"):
        wrong = "inside-" + action
        command(action, "--data", lib, "--out", alias / ".." / wrong, ok=False)
        assert not (lib / wrong).exists() and not (d / wrong).exists()
    guard = command("controls", "--data", lib, "--out", controls)
    assert guard == sha(controls.read_bytes())
    args = ["--from", snapshot, "--sha256", index, "--controls", controls, "--controls-sha256", guard]
    command("restore", "--data", d / "bad", *args[:-1], "0" * 64, ok=False)
    command("restore", "--data", lib, *args, ok=False)
    link = d / "via"
    link.symlink_to(snapshot, target_is_directory=True)
    command("restore", "--data", link / "objects" / "nested", *args, ok=False)
    assert not (snapshot / "objects" / "nested").exists()
    command(*verify)
    dst = d / "recovered"
    start = time.monotonic()
    command("restore", "--data", dst, *args)
    with service(dst, False) as (host, code, _):
        print("recovery to readiness s", round(time.monotonic() - start, 3))
        Client(host, bearer=grant).get("/versions/" + v["id"], expected=401)
        a = Client(host, code)
        assert a.get("/storage")["limits"] == limits
        check_pause(a, until)
        restore = a.get("/storage")
        assert restore["restoreAgeSeconds"] is not None
        assert 0 <= restore["restoreAgeSeconds"] <= time.monotonic() - start + 1
        assert restore["activity"]["retained"] == 0
        assert a.get("/runs/" + r["id"]) == r
        check(v, a.replay(v, package), 0)
        for vid in other:
            a.get("/versions/" + vid, expected=404)
        assert a.get("/storage")["usage"]["versions"] == 2
    file = next((snapshot / "objects").iterdir())
    file.write_bytes(b"corrupt")
    command(*verify, ok=False)
    command("restore", "--data", d / "broken", *args, ok=False)
    assert (d / "broken/RESTORING").exists()
    command("serve", "--data", d / "broken", "--port", "0", ok=False)
    # A missing referenced object blocks the next startup.
    (dst / "objects" / v["raw"]["id"]).unlink()
    command("serve", "--data", dst, "--port", "0", ok=False)
    print("snapshot, quarantine, custom retention, delete, revoke and offline replay passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-recovery-") as path:
        main(Path(path))
