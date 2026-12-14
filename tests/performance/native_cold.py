"""Time fresh native launches. Read counters only for the temporary service."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import ctypes
import http.client
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from report import cold
from sample import allocated, usage
from spill import emit, identity, service


class Process:
    def __init__(self, pid):
        self.pid = pid
        self.lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        self.clock = (ctypes.c_uint32 * 2)()
        assert ctypes.CDLL(None).mach_timebase_info(ctypes.byref(self.clock)) == 0
        assert min(self.clock) > 0

    def read(self):
        # proc_taskinfo starts with virtual size, resident size and two
        # Mach absolute time counters for user and system CPU.
        task = (ctypes.c_uint64 * 64)()
        assert self.lib.proc_pidinfo(self.pid, 4, 0, task, ctypes.sizeof(task)) >= 32
        children = (ctypes.c_int * 128)()
        assert self.lib.proc_listchildpids(self.pid, children, ctypes.sizeof(children)) == 0
        assert task[1] > 0
        return time.monotonic(), task[1], task[2] + task[3]

    def idle(self):
        start, peak, ticks = self.read()
        count = 1
        while True:
            time.sleep(1)
            end, rss, used = self.read()
            peak = max(peak, rss)
            count += 1
            if end - start >= 300:
                seconds = (used - ticks) * self.clock[0] / self.clock[1] / 1e9
                return dict(
                    interval=end - start,
                    rss=rss,
                    peakRSS=peak,
                    samples=count,
                    workers=0,
                    cpuSeconds=seconds,
                    fraction=seconds / (end - start),
                )


def launch(binary, number):
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-cold-") as temp:
        library = Path(temp) / "library"
        build = identity(binary)
        free = shutil.disk_usage(temp).free
        start = time.monotonic()
        with service(library, profile="laptop", executable=binary) as (host, _, p):
            assert host.startswith("127.0.0.1:")
            connection = http.client.HTTPConnection(host, timeout=10)
            try:
                connection.request("GET", "/readyz")
                response = connection.getresponse()
                assert response.status == 200
                response.read()
                ready = time.monotonic() - start
            finally:
                connection.close()
            emit(
                launch=number, seconds=round(ready, 6), platform="darwin-arm64", profile="laptop", **build
            )
            process = Process(p.pid)
            _, rss, _ = process.read()
            empty = allocated(library)["total"]
            if number == 20:
                emit(idle=process.idle())
                empty = max(empty, allocated(library)["total"])
            assert p.poll() is None
        assert p.returncode == 0
        cpu, highwater = usage()
        emit(resources=dict(cpuSeconds=cpu, processHighWater=highwater, rss=rss, empty=empty, free=free))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("binary", type=Path)
    cli.add_argument("--launch", type=int, choices=range(1, 21))
    args = cli.parse_args()
    if sys.platform != "darwin" or platform.machine() != "arm64" or not __debug__:
        raise SystemExit("Requires native Apple silicon with assertions enabled")
    if args.launch:
        launch(args.binary, args.launch)
        return
    records, times = [], []
    for number in range(1, 21):
        # One fresh parent per launch resets the RUSAGE_CHILDREN high-water mark.
        command = [sys.executable, "-B", __file__, str(args.binary), "--launch", str(number)]
        result = subprocess.run(
            command, check=True, timeout=400, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE
        )
        for line in result.stdout.splitlines():
            row = json.loads(line)
            emit(**row)
            records.append(row)
            if "launch" in row:
                times.append(row["seconds"])
    summary = dict(max=max(times), p95=sorted(times)[18])
    emit(**summary)
    assert not cold([*records, summary])["exceeded"]


if __name__ == "__main__":
    main()
