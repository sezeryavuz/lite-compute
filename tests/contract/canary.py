"""Canary review of a synthetic session and the disposable processes it owns."""

# SPDX-License-Identifier: Apache-2.0
import base64
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from client import Client, service
from comparisons import welch
from motion import raw, recipe, schema
from recovery import command
from transform import assay, assay_schema, clean


def variants(value):
    b = value.encode()
    return [
        b,
        base64.b64encode(b),
        base64.urlsafe_b64encode(b),
        quote(value, safe="").encode(),
        b.hex().encode(),
        hashlib.sha256(b).hexdigest().encode(),
    ]


def inspect(data, needles):
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False).encode()
    if any(item in data for item in needles):
        raise AssertionError("Synthetic value exposed")


def children(pid):
    if sys.platform == "darwin":
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        ids = (ctypes.c_int * 32)()
        n = lib.proc_listchildpids(pid, ids, ctypes.sizeof(ids))
        return [i for i in ids[: max(n, 0)] if i > 0]
    found = set()
    for path in Path(f"/proc/{pid}/task").glob("*/children"):
        try:
            found.update(map(int, path.read_text().split()))
        except FileNotFoundError:
            continue
    return found


def linux_sample(pid, parent, needles):
    # Pin the entry and verify ancestry before reading. A short-lived child
    # can vanish or stop permitting environment reads between these opens.
    # Only a complete, post-exec pair counts as a sample.
    target = os.open(f"/proc/{pid}", os.O_RDONLY | os.O_DIRECTORY)
    try:

        def read(name):
            with os.fdopen(os.open(name, os.O_RDONLY, dir_fd=target), "rb") as f:
                return f.read()

        state = read("stat").rsplit(b")", 1)[-1].split()
        if state[0] in [b"Z", b"X"] or state[1] != str(parent).encode():
            return False
        argv = read("cmdline")
        inspect(argv, needles)
        environ = read("environ")
        inspect(environ, needles)
        return (
            b"/workers/main.py\0" in argv
            and b"TZ=UTC" in environ.split(b"\0")
            and b"HOME=/nonexistent" in environ.split(b"\0")
        )
    finally:
        os.close(target)


def check_processes(proc, needles):
    # Only this test's service and one of its known, still attached direct
    # children. No process discovery outside this tree or output of argv.
    if proc.poll() is not None:
        raise AssertionError("Worker host unavailable")
    seen = False
    for pid in children(proc.pid):
        if sys.platform == "darwin":
            p = subprocess.run(
                ["/bin/ps", "eww", "-p", str(pid), "-o", "ppid=,command="],
                env={"PATH": "/usr/bin:/bin"},
                capture_output=True,
            )
            if p.returncode or p.stdout.split()[:1] != [str(proc.pid).encode()]:
                continue
            inspect(p.stdout, needles)
        else:
            try:
                if not linux_sample(pid, proc.pid, needles):
                    continue
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
        seen = True
    return seen


def main(folder):
    root = folder / "study"
    canary = uuid.uuid4().hex + "+/=" + uuid.uuid4().hex
    needles = variants(canary)
    prefix = "/settings/providers"
    route = prefix + "/zenodo"
    fixture = ["--simulate-providers"]
    # The fixture flag cannot be combined with a working live transport.
    with service(root, extra=fixture) as (host, code, proc):
        c = Client(host, code)
        c.headers["Submission-Id"] = uuid.uuid4().hex
        issued = c.post(route + "/credentials", dict(secret=canary))
        inspect(issued, needles)
        state = c.get(prefix)
        inspect(state, needles)
        assert state["credential"] and state["handle"] == issued["handle"] and not state["persistence"]
        assert state["usage"]["metadata"] == 0
        bad = c.post(
            "/providers/zenodo/previews",
            dict(operation="search", term="synthetic", page=1, size=10),
            expected=422,
        )
        assert bad["error"]["code"] == "PROFILE"
        inspect(bad, needles)
        a = c.upload(c.dataset("Motion"), raw, schema)
        r = c.fit(a, recipe)
        for mode in ("receipt", "recipe", "full"):
            parts, sums = c.export(r, mode)
            for data in [*parts.values(), sums]:
                inspect(data, needles)
        with ThreadPoolExecutor(1) as pool:

            def work():
                v = c.transform(c.upload(c.dataset("Assay"), assay, assay_schema()), clean)
                return c.fit(v, welch)

            future = pool.submit(work)
            sampled = False
            while not future.done():
                sampled = check_processes(proc, needles) or sampled
                time.sleep(0.025)
            study = future.result()
            assert sampled, "No complete worker sample. Check process visibility."
        inspect(study, needles)
        assert c.get(prefix)["usage"]["metadata"] == 0
        test = c.post(route + "/tests/preview")
        assert c.post(route + "/tests", dict(confirmation=test["confirmation"]))["reachable"]
        assert c.get(prefix)["usage"]["metadata"] == 1
    snapshot = folder / "snapshot"
    controls = folder / "controls"
    restored = folder / "restored"
    index = command("backup", "--data", root, "--out", snapshot)
    guard = command("controls", "--data", root, "--out", controls)
    command(
        "restore",
        "--data",
        restored,
        "--from",
        snapshot,
        "--sha256",
        index,
        "--controls",
        controls,
        "--controls-sha256",
        guard,
    )
    with service(restored, False, extra=fixture) as (host, code, _):
        c = Client(host, code)
        state = c.get(prefix)
        assert not state["connected"] and "handle" not in state
        assert state["usage"]["metadata"] == 1
        c.call("DELETE", route + "/credentials/" + issued["handle"], expected=404)
        c.post(route + "/connect", dict(confirm=True))
        stale = c.post(route + "/tests", dict(confirmation=test["confirmation"]), expected=412)
        assert stale["error"]["code"] == "STALE_PREVIEW"
        fresh = c.post(route + "/tests/preview")
        blocked, h = c.call(
            "POST", route + "/tests", dict(confirmation=fresh["confirmation"]), expected=429
        )
        assert blocked["error"]["code"] == "COOLDOWN" and int(h["Retry-After"]) > 86000
        inspect(blocked, needles)
        assert c.get(prefix)["usage"]["metadata"] == 1
    for path in folder.rglob("*"):
        if path.is_file():
            inspect(path.read_bytes(), needles)
    print(
        "Canary absent from observed workers, responses, exports, persisted state, controls and restore"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-canary-") as temp:
        main(Path(temp))
