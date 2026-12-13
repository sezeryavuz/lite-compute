"""Local observations for a single LiteCompute service and its direct workers."""

# SPDX-License-Identifier: Apache-2.0
import ctypes
import os
import resource
import sys
import threading
from pathlib import Path


def allocated(root):
    found = {}
    for top in root.iterdir():
        files = top.rglob("*") if top.is_dir() else [top]
        total = spill = 0
        try:
            for f in files:
                try:
                    n = f.stat().st_blocks * 512
                    total += n
                    if "spill" in f.parts:
                        spill += n
                except FileNotFoundError:
                    pass
        except FileNotFoundError:
            pass
        if top.name == "scratch":
            found["spill"] = spill
        found[top.name] = total
    found["total"] = sum(v for k, v in found.items() if k != "spill")
    return found


def rss_sampler():
    if sys.platform == "darwin":
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")

        def rss(pid):
            task = (ctypes.c_ulonglong * 64)()
            if lib.proc_pidinfo(pid, 4, 0, task, ctypes.sizeof(task)) > 0:
                return task[1]
            return 0

        def children(pid):
            pids = (ctypes.c_int * 128)()
            n = lib.proc_listchildpids(pid, pids, ctypes.sizeof(pids))
            return pids[: max(0, n)]
    elif sys.platform == "linux":

        def rss(pid):
            try:
                return int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
            except (OSError, IndexError):
                return 0

        def children(pid):
            found = set()
            for task in Path(f"/proc/{pid}/task").glob("*/children"):
                try:
                    found.update(map(int, task.read_text().split()))
                except OSError:
                    pass
            return found
    else:
        raise RuntimeError("Unsupported observation host")

    def sample(pid):
        workers = [rss(w) for w in children(pid) if w > 0]
        return rss(pid) + sum(workers), max(workers, default=0)

    return sample


def usage():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime, r.ru_maxrss * (1 if sys.platform == "darwin" else 1024)


class Sample:
    def __init__(self, pid, folder):
        self.peak = {}
        self.stop = threading.Event()
        self.get = rss_sampler()
        self.pid, self.folder = pid, folder
        self.problem = None

    def __enter__(self):
        self.thread = threading.Thread(target=self.observe, daemon=True)
        self.thread.start()
        return self

    def observe(self):
        count = 0
        try:
            while not self.stop.is_set():
                tree, worker = self.get(self.pid)
                current = {"rss": tree, "worker": worker}
                if count % 4 == 0:
                    disk = allocated(self.folder)
                    current.update({k: disk.get(k, 0) for k in ("total", "scratch", "spill", "staging")})
                self.peak = {
                    k: max(self.peak.get(k, 0), current.get(k, 0))
                    for k in self.peak.keys() | current.keys()
                }
                count += 1
                self.stop.wait(0.01)
        except Exception as e:
            self.problem = e

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()
        if self.problem:
            raise self.problem
        assert self.peak["rss"] > 0
