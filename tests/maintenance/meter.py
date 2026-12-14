"""Exercise measurement failures without running Docker or reading a live cgroup."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
import hosted
from service_meter import blocks, controls, disk, group_of, period, resident, summarize, validate

rejected = 0


def refuse(fn, *args):
    global rejected
    try:
        fn(*args)
    except (ValueError, OSError, KeyError, AssertionError):
        rejected += 1
        return
    raise AssertionError("Accepted incomplete or conflicting measurement")


def groups(base):
    container = "a" * 64
    for bad in ("", "0::/\n", "1:cpu:/job\n", "0::/../test\n", "0::/a//b\n", "0::/name\n0::/other\n"):
        refuse(group_of, bad)
    entries = {
        "memory.max": str(2**30),
        "pids.max": "72",
        "cpu.max": "100000 100000",
        "memory.events": "low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\n",
    }
    for name in [container, "docker-" + container + ".scope"]:
        path = base / group_of("0::/test/" + name + "\n").name
        path.mkdir()
        for key, value in entries.items():
            (path / key).write_text(value)
        controls(path, container)
        refuse(controls, path, "b" * 64)
        for key, value in [
            ("memory.max", "max"),
            ("memory.max", str(2**30 + 1)),
            ("pids.max", "128"),
            ("cpu.max", "200000 100000"),
            ("cpu.max", "0 0"),
            ("memory.events", "oom 1\noom_kill 0\n"),
            ("memory.events", "oom 0\noom_kill 1\n"),
            ("memory.events", "oom 0\n"),
        ]:
            (path / key).write_text(value)
            refuse(controls, path, container)
            (path / key).write_text(entries[key])
        (path / "memory.max").unlink()
        refuse(controls, path, container)
    probe = base / "blocks"
    probe.mkdir()
    (probe / "a").write_bytes(b"a" * 65536)
    assert blocks(probe) == (probe / "a").stat().st_blocks * 512
    assert blocks(probe / "gone") == 0
    (probe / "alias").symlink_to(probe / "a")
    refuse(blocks, probe)


def process(base):
    # RSS and its high-water mark must come from the same status read.
    status = base / "status"
    statm = base / "statm"
    statm.write_text("13 12 0 0 0 0 0\n")
    status.write_bytes(b"Name:\tworker\xff\nVmHWM:\t 11 kB\nVmRSS:\t 9 kB\n")
    assert resident(base) == (9216, 11264)
    for invalid in (
        b"",
        b"VmRSS: 9 kB\n",
        b"VmHWM: 11 kB\n",
        b"VmRSS: 9 kB\nVmHWM: 8 kB\n",
        b"VmRSS: 9.0 kB\nVmHWM: 11 kB\n",
        b"VmRSS: 9 kB\nVmRSS: 8 kB\nVmHWM: 11 kB\n",
        b"VmRSS: 9 kB\nVmHWM: 11 MB\n",
        b"VmRSS: -1 kB\nVmHWM: 11 kB\n",
        b"VmRSS: 1 kB\nVmHWM: 11 kB extra\n",
    ):
        status.write_bytes(invalid)
        refuse(resident, base)
    status.write_bytes(b"Name: worker\nState: Z (zombie)\n")
    refuse(resident, base)
    statm.write_text("0 0 0 0 0 0 0\n")
    assert resident(base) == (0, 0)
    status.write_text("VmRSS: 0 kB\n")
    refuse(resident, base)
    status.unlink()
    refuse(resident, base)


def windows():
    one = dict(
        memory=1024, cgroupPeak=2048, cpuUs=500000, rss=2048, processes=1, worker=0, workerHighWater=0
    )
    two = dict(
        one, memory=4096, cgroupPeak=8192, cpuUs=600000, processes=2, worker=1024, workerHighWater=1536
    )
    end = dict(one, cgroupPeak=8192, cpuUs=1500000)
    samples = [(100, one), (100 + 10**9, two), (100 + 4 * 10**9, end)]
    report = summarize(samples)
    assert report["meanCPU"] == 0.25 and report["meanMemory"] == 3328
    assert report["maxGapNs"] == 3000000000 and report["elapsedNs"] == 4000000000
    assert not set(report) & set(disk)
    for key in report:
        refuse(validate, {k: v for k, v in report.items() if k != key})
    for key, value in dict(
        cgroupPeak=True,
        samples=1,
        maxGapNs=1,
        cpuStartUs=1500000,
        meanCPU=1.0,
        duration=float("inf"),
        workerHighWater=1023,
        processes=1,
        meanMemory=5000,
    ).items():
        refuse(validate, dict(report, **{key: value}))
    for altered in ([], samples[:1], list(reversed(samples)), [samples[0], samples[0]]):
        refuse(summarize, altered)
    for change in (
        {"cpuUs": 1},
        {"memory": 999999},
        {"cgroupPeak": 2**30 + 1},
        {"rss": False},
        {"processes": 2, "worker": 256, "workerHighWater": 255},
        {"processes": 0},
        {"processes": 73},
        {"new": 1},
    ):
        refuse(summarize, [*samples[:2], (samples[2][0], dict(end, **change))])
    for _, hit in samples:
        hit.update(dict.fromkeys(disk, 0))
        hit["catalog.sqlite"] = 4096
    one["scratch"] = 8192
    two["objects"] = 4096
    measured = summarize(samples)
    assert measured["meanTrackedBytes"] == 9216 and measured["trackedPeak"] == 12288
    refuse(validate, dict(measured, trackedPeak=9216 - 1))
    refuse(validate, dict(measured, meanTrackedBytes=14000))
    # One four-second window, plus two one-second services with a large
    # launch charge. A total counter and a simple mean would both be wrong.
    brief = summarize([(100, dict(two, cpuUs=850000)), (100 + 10**9, dict(end, cpuUs=1600000))])
    start = [{"resources": item} for item in [measured, brief, brief]]
    final = dict(status="verified", services=3)
    observed = period([*start, final])
    assert observed["elapsedNs"] == 6 * 10**9
    assert observed["samples"] == 7 and observed["maxGapNs"] == 3 * 10**9
    assert observed["cpuSeconds"] == 2.5 and observed["meanCPU"] == round(2.5 / 6, 8)
    assert observed["cpuBeforeSampling"] == 2.2
    assert observed["meanMemory"] == 3584
    assert observed["meanTrackedBytes"] == round((9216 * 4 + 8192 * 2) / 6)
    assert observed["peaks"]["trackedPeak"] == 12288
    assert observed["peaks"]["scratch"] == 8192
    assert observed["peaks"]["cgroupPeak"] == 8192
    no_disk = [{"resources": report}] * 4
    done = dict(status="verified", memoryMeasured=True, executions=4)
    remote = period([*no_disk, done])
    assert "meanTrackedBytes" not in remote and "scratch" not in remote["peaks"]
    assert remote["cpuSeconds"] == 4 and remote["cpuBeforeSampling"] == 2
    for invalid in [
        [],
        start,
        start + [done],
        start[1:] + [final],
        [*start, dict(final, status="unverified")],
        [*start, dict(final, services=3.0)],
        [*start, dict(final, extra=True)],
        [*start, final, final],
        [*start, final, {}],
        [*no_disk, dict(done, memoryMeasured=1)],
        [*no_disk, dict(done, memoryMeasured=False)],
        [*no_disk[1:], start[0], done],
        [dict(start[0], extra=True), *start[1:], final],
        [*start[:2], {"resources": dict(measured, elapsedNs=1)}, final],
    ]:
        refuse(period, invalid)
    # Exercise the actual stop path. Only successful reports may be emitted.
    events = []
    fake = Mock()
    fake.is_alive.return_value = False

    def stub(op, *args, **kwargs):
        return "false" if op == "inspect" else ""

    with patch.multiple(hosted, listener=fake, emit=events.append, docker=stub, create=True):
        for bad in ({}, {"cgroupPeak": 0}, {"cgroupPeak": 1}, {"cgroupPeak": False}, {"cgroupPeak": -30}):
            hosted.stats.clear()
            hosted.stats.update(bad)
            refuse(hosted.stop)
        assert not events and not hosted.reports
        hosted.stats.update(measured)
        fake.is_alive.return_value = True
        refuse(hosted.stop)
        assert not events and not hosted.reports
        fake.is_alive.return_value = False
        hosted.stop()
        assert events == [dict(resources=measured)] and hosted.reports == [measured]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-meter-") as folder:
        groups(Path(folder))
        process(Path(folder))
    windows()
    print("Two group layouts, weighted usage, shutdown and", rejected, "invalid measurements checked")
