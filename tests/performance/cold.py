"""Twenty new libraries and a five-minute idle check on the last launch."""

# SPDX-License-Identifier: Apache-2.0
import os
import shutil
import time

import hosted as h


def cpu_idle():
    pid = h.docker("inspect", "-f", "{{.State.Pid}}", h.service)
    proc = h.Path("/proc") / pid / "cgroup"
    if not proc.exists():
        raise RuntimeError("Run the idle measurement on the Linux Docker host")
    cg = h.Path("/sys/fs/cgroup") / proc.read_text().strip().split("0::")[-1].lstrip("/")

    def counters():
        processes = (cg / "cgroup.procs").read_text().split()
        assert processes == [pid], "A worker remained active"
        cpu = int((cg / "cpu.stat").read_text().split("usage_usec ")[1].split()[0])
        pages = int((h.Path("/proc") / pid / "statm").read_text().split()[1])
        memory = int((cg / "memory.current").read_text())
        return time.monotonic(), cpu, pages * os.sysconf("SC_PAGE_SIZE"), memory

    t, cpu, _, _ = counters()
    time.sleep(300)
    end, used, rss, cg_bytes = counters()
    return dict(
        interval=end - t,
        rss=rss,
        cgroup=cg_bytes,
        cpuSeconds=(used - cpu) / 1e6,
        fraction=(used - cpu) / 1e6 / (end - t),
    )


def main():
    cold = []
    for trial in range(20):
        data = h.volume("cold-" + str(trial))
        ready = h.start(data, True)
        cold.append(ready)
        h.emit({"launch": trial + 1, "seconds": ready})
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
    assert p95 <= 5 and idle["rss"] <= 64 * 2**20 and idle["fraction"] < 0.01


if __name__ == "__main__":
    try:
        main()
    finally:
        h.cleanup()
