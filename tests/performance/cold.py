"""Twenty new libraries and a five-minute idle check on the last launch."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
import re
import shutil
import sys
import time

from report import linux_idle

if __name__ == "__main__" and sys.argv[1:] == ["--identity"]:
    from spill import identity

    print(json.dumps(identity("/app/litecompute")))
    sys.exit(0)

import hosted as h


def build():
    h.image, platform = h.docker(
        "image", "inspect", "--format", "{{.Id}} {{.Os}}-{{.Architecture}}", h.image
    ).split()
    assert re.fullmatch("sha256:[0-9a-f]{64}", h.image)
    assert platform in ("linux-arm64", "linux-amd64")
    paths = ("tests", "testdata")
    mounts = ["type=bind,src=" + str(h.root / p) + ",dst=/trial/" + p + ",readonly" for p in paths]
    record = json.loads(
        h.once(
            "identity", "-B", "/trial/tests/performance/cold.py", "--identity", mounts=mounts, python=True
        )
    )
    assert set(record) == {"revision", "binary"} and re.fullmatch("[0-9a-f]{40}", record["revision"])
    assert re.fullmatch("[0-9a-f]{64}", record["binary"])
    return dict(**record, platform=platform, profile="small", image=h.image[7:])


def cpu_idle():
    pid = h.docker("inspect", "-f", "{{.State.Pid}}", h.service)
    proc = h.Path("/proc") / pid / "cgroup"
    if not proc.exists():
        raise RuntimeError("Run the idle measurement on the Linux Docker host")
    cg = h.group_of(proc.read_text())

    def counters():
        processes = (cg / "cgroup.procs").read_text().split()
        assert pid in processes
        cpu = int((cg / "cpu.stat").read_text().split("usage_usec ")[1].split()[0])
        pages = int((h.Path("/proc") / pid / "statm").read_text().split()[1])
        memory = int((cg / "memory.current").read_text())
        return time.monotonic_ns(), cpu, pages * os.sysconf("SC_PAGE_SIZE"), memory, len(processes) - 1

    t, cpu, rss, memory, workers = counters()
    readings = [[0, 0, rss, memory, workers]]
    for _ in range(300):
        time.sleep(1)
        stamp, used, rss, memory, workers = counters()
        readings.append([stamp - t, used - cpu, rss, memory, workers])
    return dict(readings=readings)


def main():
    cold = []
    meta = build()
    for trial in range(20):
        data = h.volume("cold-" + str(trial))
        ready = h.start(data, True)
        cold.append(ready)
        assert h.docker("inspect", "-f", "{{.Image}}", h.service) == h.image
        h.emit({"launch": trial + 1, "seconds": ready, **meta})
        if trial == 19:
            idle = cpu_idle()
            h.emit({"idle": idle})
        h.stop()
        if data.startswith("type=bind"):
            path = h.Path(data.split("src=")[1])
            assert path.name.startswith(h.prefix + "-cold-")
            shutil.rmtree(path)
    p95 = sorted(cold)[18]
    h.emit({"p95": p95, "max": max(cold)})
    observed = linux_idle(idle, h.reports[-1])
    assert p95 <= 5 and observed["peakRSS"] <= 64 * 2**20 and observed["fraction"] < 0.01


if __name__ == "__main__":
    try:
        main()
    finally:
        h.cleanup()
