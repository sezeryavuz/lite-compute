"""Validate the measurement window of one synthetic Docker service lifetime."""

# SPDX-License-Identifier: Apache-2.0
import math
import stat
from pathlib import Path

ceiling = 2**30
disk = ("objects", "staging", "scratch", "catalog.sqlite", "catalog.sqlite-journal")
sampled = ("memory", "cpuUs", "rss", "processes", "worker", "workerHighWater")


def group_of(membership):
    # A Docker daemon in a different VM can report a pid that also exists
    # locally. Require the actual local cgroup of this one container.
    if not membership.startswith("0::/") or membership.count("\n") != 1 or not membership.endswith("\n"):
        raise ValueError("Expected a local unified cgroup")
    parts = membership[4:-1].split("/")
    if any(x in {"", ".", ".."} for x in parts):
        raise ValueError("Expected a private container cgroup")
    return Path("/sys/fs/cgroup").joinpath(*parts)


def controls(cg, container):
    # Docker uses either a cgroupfs path or a systemd scope.
    if cg.name not in (container, "docker-" + container + ".scope"):
        raise ValueError("Service and Docker control group differ")
    if int((cg / "memory.max").read_text()) != ceiling:
        raise ValueError("Wrong service memory ceiling")
    if int((cg / "pids.max").read_text()) != 72:
        raise ValueError("Wrong service task ceiling")
    quota, period = map(int, (cg / "cpu.max").read_text().split())
    if quota != period or quota <= 0:
        raise ValueError("Expected a one-core ceiling")
    events = dict(line.split() for line in (cg / "memory.events").read_text().splitlines())
    if any(int(events[k]) != 0 for k in ("oom", "oom_kill")):
        raise ValueError("Out of memory during service trial")


def resident(proc):
    # Keep the process RSS and its observed high water in the same
    # /proc snapshot. A worker can exit between two separate reads.
    values = {}
    for line in (proc / "status").read_bytes().splitlines():
        key, _, data = line.partition(b":")
        if key not in (b"VmRSS", b"VmHWM"):
            continue
        value, unit = data.split()
        if key in values or not value.isdigit() or unit != b"kB":
            raise ValueError("Invalid resident measurement")
        values[key] = int(value) * 1024
    if not values:
        # A process can still have an entry after releasing its address
        # space. Only count zero if the kernel confirms zero pages.
        if (proc / "statm").read_bytes().split() == [b"0"] * 7:
            return 0, 0
    if len(values) != 2 or values[b"VmHWM"] < values[b"VmRSS"]:
        raise ValueError("Incomplete resident measurement")
    return values[b"VmRSS"], values[b"VmHWM"]


def blocks(path):
    # Restrict to regular files and tolerate a file that disappeared
    # while sampling. Report allocated blocks, separate from logical size.
    try:
        s = path.lstat()
        if stat.S_ISREG(s.st_mode):
            return s.st_blocks * 512
        if stat.S_ISDIR(s.st_mode):
            return sum(blocks(child) for child in path.iterdir())
    except FileNotFoundError:
        return 0
    raise ValueError("Unexpected test storage entry")


def integer(n, minimum=1):
    return type(n) is int and n >= minimum


def validate(record):
    required = {
        *sampled,
        "cgroupPeak",
        "elapsedNs",
        "cpuStartUs",
        "duration",
        "samples",
        "maxGapNs",
        "meanCPU",
        "meanMemory",
    }
    if "trackedPeak" in record:
        required.update((*disk, "trackedPeak", "meanTrackedBytes"))
    assert required == record.keys(), "Incomplete service measurements"
    for k in required - {"duration", "meanCPU"}:
        assert integer(record[k], 0 if k in {*disk, "worker", "workerHighWater", "cpuStartUs"} else 1), k
    for k in ("duration", "meanCPU"):
        assert type(record[k]) is float and math.isfinite(record[k]) and record[k] > 0
    assert record["samples"] >= 2
    assert record["meanMemory"] <= record["memory"] <= record["cgroupPeak"] <= ceiling
    assert record["worker"] <= record["rss"] and record["workerHighWater"] >= record["worker"]
    assert record["processes"] <= 72
    assert record["worker"] == 0 or record["processes"] > 1
    if "trackedPeak" in record:
        assert record["catalog.sqlite"] > 0
        assert 0 < record["meanTrackedBytes"] <= record["trackedPeak"]
        assert max(record[k] for k in disk) <= record["trackedPeak"] <= sum(record[k] for k in disk)
    ns = record["elapsedNs"]
    assert record["maxGapNs"] <= ns <= record["maxGapNs"] * (record["samples"] - 1)
    assert record["duration"] == round(ns / 1e9, 5)
    cpu = record["cpuUs"] - record["cpuStartUs"]
    assert cpu > 0 and record["meanCPU"] == round(cpu * 1000 / ns, 5)


def summarize(samples):
    assert len(samples) >= 2
    keys = samples[0][1].keys()
    files = "catalog.sqlite" in keys
    expected = {*sampled, "cgroupPeak"}
    if files:
        expected.update(disk)
    memory_ns = bytes_ns = gap = 0
    for i, (stamp, hit) in enumerate(samples):
        assert integer(stamp) and hit.keys() == expected
        assert all(integer(hit[k], 0) for k in keys)
        assert 0 < hit["memory"] <= hit["cgroupPeak"] <= ceiling
        assert 0 < hit["processes"] <= 72 and hit["rss"] > 0
        assert hit["worker"] <= hit["rss"] and (hit["processes"] > 1 or hit["worker"] == 0)
        assert hit["workerHighWater"] >= hit["worker"]
        if i:
            last, old = samples[i - 1]
            dt = stamp - last
            assert dt > 0 and hit["cpuUs"] >= old["cpuUs"] and hit["cgroupPeak"] >= old["cgroupPeak"]
            gap = max(dt, gap)
            memory_ns += dt * old["memory"]
            if files:
                bytes_ns += dt * sum(old[k] for k in disk)
    ns = samples[-1][0] - samples[0][0]
    cpu = samples[-1][1]["cpuUs"] - samples[0][1]["cpuUs"]
    report = {k: max(s[k] for _, s in samples) for k in sorted(keys)}
    report.update(
        samples=len(samples),
        elapsedNs=ns,
        maxGapNs=gap,
        cpuStartUs=samples[0][1]["cpuUs"],
        duration=round(ns / 1e9, 5),
        meanMemory=round(memory_ns / ns),
        meanCPU=round(cpu * 1000 / ns, 5),
    )
    if files:
        report.update(
            meanTrackedBytes=round(bytes_ns / ns),
            trackedPeak=max(sum(s[k] for k in disk) for _, s in samples),
        )
    validate(report)
    return report


def period(rows):
    """Combine sampled service lifetimes. Do not interpolate through downtime."""
    assert rows and all(type(row) is dict for row in rows)
    complete = rows[-1]
    assert complete.get("status") == "verified"
    assert not any("status" in row for row in rows[:-1])
    if "services" in complete:
        assert set(complete) == {"status", "services"}
        count = complete["services"]
        assert integer(count) and count == 3
    else:
        assert set(complete) == {"status", "memoryMeasured", "executions"}
        count = complete["executions"]
        assert integer(count) and count == 4 and complete["memoryMeasured"] is True
    windows = []
    for row in rows:
        if "resources" in row:
            assert set(row) == {"resources"} and type(row["resources"]) is dict
            windows.append(row["resources"])
    assert len(windows) == count
    return combine(windows)


def combine(windows):
    """Weight disjoint service windows by observed time. Exclude unmeasured gaps."""
    assert windows
    for record in windows:
        validate(record)
    assert all(row.keys() == windows[0].keys() for row in windows)
    count = len(windows)
    ns = sum(row["elapsedNs"] for row in windows)
    startup = sum(row["cpuStartUs"] for row in windows)
    cpu = sum(row["cpuUs"] for row in windows) - startup

    def weighted(name):
        return round(sum(row[name] * row["elapsedNs"] for row in windows) / ns)

    levels = ["cgroupPeak", "memory", "rss", "worker", "workerHighWater", "processes"]
    result = dict(
        lifetimes=count,
        elapsedNs=ns,
        samples=sum(row["samples"] for row in windows),
        maxGapNs=max(row["maxGapNs"] for row in windows),
        cpuSeconds=cpu / 1e6,
        cpuBeforeSampling=startup / 1e6,
        meanCPU=round(cpu * 1000 / ns, 8),
        meanMemory=weighted("meanMemory"),
    )
    if "trackedPeak" in windows[0]:
        result["meanTrackedBytes"] = weighted("meanTrackedBytes")
        levels.extend((*disk, "trackedPeak"))
    result["peaks"] = {name: max(row[name] for row in windows) for name in levels}
    return result
