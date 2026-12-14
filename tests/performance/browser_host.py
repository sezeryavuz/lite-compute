"""Optional, disposable Linux VM proof of denied-egress browser operation."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import hosted as h


def journey(folder, replay, current):
    pid = h.docker("inspect", "-f", "{{.State.Pid}}", h.service)
    assert pid.isdigit() and int(pid) > 1
    entry = Path(__file__).with_name("offline_browser.py").resolve()
    result = subprocess.run(
        ["nsenter", "-t", pid, "-n", "python3", "-IB", entry, folder],
        input=json.dumps(dict(code=h.owner, replay=replay, current=current)),
        text=True,
        capture_output=True,
        env={"PATH": "/usr/bin:/bin"},
        timeout=360,
    )
    assert h.owner not in result.stdout + result.stderr
    if result.returncode:
        for line in result.stderr.splitlines()[-32:]:
            if line.startswith(
                (
                    "TimeoutError:",
                    "AssertionError",
                    "RuntimeError: WebDriver",
                    "FileNotFoundError",
                    "OSError",
                    "PermissionError",
                    "ConnectionRefusedError",
                    "KeyError",
                    "IndexError",
                )
            ):
                print(line[:96])
        raise RuntimeError("Disconnected browser rehearsal stopped")
    report = json.loads(result.stdout)
    assert len(report["runs"]) == 3
    h.emit({"replay" if replay else "browser": report})
    return [item["core"] for item in report["runs"]]


def run():
    assert os.geteuid() == 0 and os.environ["LC_ISOLATED_VM"] == "1"
    assert os.getenv("LC_DISPOSABLE_STORAGE")
    initial = h.volume("before")
    saved = h.volume("backup")
    recovered = h.volume("restored")
    upstream = h.image
    baseline = os.getenv("LC_PRIOR_IMAGE", upstream)
    assert baseline.startswith("lite-compute-dev:")
    current = not h.historical_methods(baseline, upstream)
    h.image = baseline
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-") as tmp:
        os.chown(tmp, 65533, 65533)
        start = time.monotonic()
        ready = h.start(initial, True)
        expected = journey(tmp, False, current)
        h.emit(dict(ready=ready, throughExport=round(time.monotonic() - start, 5), disk=h.size(initial)))
        assert h.trial("provider-balance")["offline"]
        h.stop()
        pair = [initial + ",dst=/data", saved + ",dst=/saved"]
        backup = h.once("save", "backup", "--data", "/data", "--out", "/saved/copy", mounts=pair)
        assert len(backup) == 64
        h.image = upstream
        if baseline != upstream:
            h.upgrade_volume(pair, same_schema=current)
        update = h.start(initial)
        assert h.trial("provider-balance")["offline"]
        h.stop()
        guards = h.once(
            "protect", "controls", "--data", "/data", "--out", "/saved/protected", mounts=pair
        )
        assert len(guards) == 64
        start = time.monotonic()
        h.image = baseline
        h.once(
            "restore",
            "restore",
            "--data",
            "/data",
            "--from",
            "/saved/copy",
            "--sha256",
            backup,
            "--controls",
            "/saved/protected",
            "--controls-sha256",
            guards,
            mounts=[recovered + ",dst=/data", saved + ",dst=/saved,readonly"],
        )
        h.start(recovered)
        h.emit(
            dict(update=update, rollback=round(time.monotonic() - start, 5), backupBytes=h.size(saved))
        )
        assert journey(tmp, True, current) == expected
        assert h.trial("provider-balance")["offline"]
        h.stop()
        assert all(0 < x["cgroupPeak"] <= 2**30 for x in h.reports)
        h.emit(dict(status="verified", services=len(h.reports)))
        h.image = upstream


if __name__ == "__main__":
    try:
        run()
    finally:
        h.cleanup()
