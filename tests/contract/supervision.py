# SPDX-License-Identifier: Apache-2.0
"""Watch only this test's worker as its serving process abruptly exits."""

import os
import select
import subprocess
import sys
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path

from canary import children
from client import Client, service
from formats import col
from validation import submit, wait_for


@contextmanager
def listen(pid):
    if sys.platform == "linux":
        handle = os.pidfd_open(pid)
        try:
            yield lambda seconds: bool(select.select([handle], [], [], seconds)[0])
        finally:
            os.close(handle)
    else:
        assert sys.platform == "darwin"
        with closing(select.kqueue()) as kq:
            event = select.kevent(
                pid,
                filter=select.KQ_FILTER_PROC,
                flags=select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                fflags=select.KQ_NOTE_EXIT,
            )
            kq.control([event], 0)
            yield lambda seconds: bool(kq.control(None, 1, seconds))


def detached(directory):
    binary = Path(sys.argv[1]).resolve()
    home = binary.parent
    exact = [binary, "exact-child"]
    python = [
        home / "python/bin/python3",
        "-I",
        "-B",
        home / "workers/main.py",
        "",
        "",
        "stats-probe",
        "small",
    ]
    for args in (exact, python):
        # Naming the correct parent cannot substitute for a kernel binding.
        for env in ({}, {"LC_SUPERVISOR": str(os.getpid())}):
            test = subprocess.run(
                args, cwd=directory, env=env, input=b'{"action":"probe"}', capture_output=True, timeout=10
            )
            assert test.returncode != 0 and not test.stdout and not test.stderr
    assert not list(directory.iterdir())
    print("Four unsupervised worker starts denied")


def supervised(root):
    with service(root) as (host, code, proc):
        c = Client(host, code)
        dataset = c.dataset("Parent lifetime")
        grant = c.post("/datasets/" + dataset + "/drafts", b"x\n" + b"1.23\n" * 460000)
        spec = dict(format="csv", columns=[col("x", "decimal", scale=2, unit="mm")])
        task, _ = submit(c, grant, spec)
        wait_for(c, task, "running", False)
        until = time.monotonic() + 15
        while not any(f.stat().st_size > 0 for f in (root / "scratch").glob("lc-*/normalized.tsv")):
            assert time.monotonic() < until
            time.sleep(0.005)
        (pid,) = children(proc.pid)
        with listen(pid) as exited:
            assert pid in children(proc.pid) and not exited(0)
            start = time.monotonic()
            proc.kill()
            proc.wait(timeout=10)
            # Keep ownership of the temporary library until the worker
            # has exited even when testing an older implementation.
            assert exited(120), "Worker outlived its maximum deadline"
            elapsed = time.monotonic() - start
    with service(root, fresh=False) as (host, code, _):
        c = Client(host, code)
        state, _ = wait_for(c, task, "failed")
        assert state["validation"]["error"]["code"] == "INTERRUPTED"
        assert "table" not in state and not state["material"]["id"]
        assert c.get("/storage")["usage"]["scratch"] == 0
    print("Parent loss to worker exit in seconds", round(elapsed, 6), flush=True)
    assert elapsed < 2, "Worker continued after process termination"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-worker-exit-") as tmp:
        detached(Path(tmp))
        supervised(Path(tmp) / "library")
