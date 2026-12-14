"""Recompute bounded synthetic benchmark summaries without application imports."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import math
import re
import statistics
from pathlib import Path

MIB = 2**20
root = Path(__file__).resolve().parents[2] / "testdata"


def number(value, minimum=0):
    assert type(value) in (int, float) and math.isfinite(value) and value >= minimum
    return value


def size(value, minimum=1):
    assert type(value) is int and value >= minimum
    return value


def aggregate(values):
    samples = sorted(values)
    assert all(math.isfinite(x) and x >= 0 for x in samples)
    return {
        key: round(value, 6)
        for key, value in dict(
            median=statistics.median(samples),
            p95=samples[math.ceil(0.95 * len(samples)) - 1],
            maximum=samples[-1],
        ).items()
    }


def summarize(name, records):
    assert not any(row.get("failed") for row in records)
    assert len({row["revision"] for row in records}) == 1
    assert re.fullmatch("[0-9a-f]{40}", records[0]["revision"])
    assert len({row["profile"] for row in records}) == 1
    assert all(row["steady"] > 0 and row["peak"]["rss"] > 0 for row in records)
    assert len({row["source"] for row in records}) == 1
    assert len({row["core"] for row in records}) == 1
    assert all(re.fullmatch("[a-f0-9]{64}", records[0][k]) for k in ("source", "core"))
    profile = records[0]["profile"]
    if name == "A":
        ref = json.loads((root / "vectors.json").read_bytes())
        assert records[0]["source"] == ref["raw"][0] and records[0]["core"] == ref["core"][0]
    if name in {"legacy", "near-limit"}:
        assert records[0]["core"] == json.loads((root / "legacy.json").read_bytes())["digest"]
    historical = profile == "large" and len(records) == 3
    extended = name == "D" and profile == "large" and len(records) == 34
    if historical:
        assert name == "D" and [r["trial"] for r in records] == [1, 2, 3]
        timed = records
    else:
        assert [size(r["trial"], 0) for r in records] == list(range(34 if extended else 31))
        assert all(r["warmup"] is (r["trial"] == 0) for r in records)
        # Additional full runs check reproducibility and worst-case usage.
        # Keep them out of the predeclared sample of 30 for timing and CPU.
        timed = records[1:31]
    result = dict(
        workload=name, trials=len(timed), errors=0, profile=profile, revision=records[0]["revision"]
    )
    if historical:
        result["historicalDrill"] = True
    keys = set(records[0]["seconds"])
    assert all(row["seconds"].keys() == keys for row in records)
    timing = {key: aggregate(row["seconds"][key] for row in timed) for key in sorted(keys)}
    result["seconds"] = timing
    result["cpuSeconds"] = round(
        sum(row["cpuSeconds"] if "cpuSeconds" in row else row["peak"]["cpuUs"] / 1e6 for row in timed), 5
    )
    peaks = {
        key: max(r["peak"].get(key, 0) for r in records)
        for key in (
            "rss",
            "total",
            "scratch",
            "staging",
            "objects",
            "cgroupPeak",
            "spill",
            "worker",
            "workerHighWater",
        )
    }
    peaks.update(
        steady=max(r["steady"] for r in records),
        processHighWater=max(r.get("processHighWater", 0) for r in records),
    )
    result["peakBytes"] = {k: v for k, v in peaks.items() if v}
    ceiling = {"small": 1024, "laptop": 1024, "large": 8192}[profile]
    limits = {
        "A": {"answer": 1, "replay": 2},
        "B": {"answer": 15 if profile == "small" else 8},
        "C": {"freeze": 15, "fit": 12 if profile == "small" else 6, "replay": 30},
        "legacy": {"freeze": 10, "fit": 3, "roundTrip": 15},
        "D": dict.fromkeys(keys, 540 if profile == "large" else 110),
    }
    failures = [
        key
        for key, limit in limits.get("C" if name == "C64" else name, {}).items()
        if timing[key]["p95"] > limit
    ]
    # A short peak can occur between samples. Neither the high-water mark
    # of one process nor the sampled sum can rule out a larger tree peak.
    # Either is enough to show a breach. Do not add peaks at different times.
    # Spill studies already report the process ceiling separately below.
    rss = peaks["rss"]
    if name != "D":
        rss = max(rss, peaks["processHighWater"], peaks["workerHighWater"])
    if rss > MIB * {"A": 128, "B": 512, "legacy": 384, "C": 768, "C64": 768}.get(name, ceiling):
        failures.append("rss")
    if (profile == "small" or any("cgroupPeak" in r["peak"] for r in records)) and not all(
        0 < r["peak"].get("cgroupPeak", 0) <= ceiling * MIB for r in records
    ):
        failures.append("cgroup")
    if peaks["steady"] > MIB * {"legacy": 32, "C": 100, "C64": 100}.get(name, 204800):
        failures.append("steady")
    if name == "D":
        if peaks["scratch"] > ceiling * MIB:
            failures.append("scratch")
        if peaks["processHighWater"] > ceiling * MIB:
            failures.append("processHighWater")
        if not all(r["withinTarget"] for r in records):
            failures.append("stage deadline")
        if extended:
            result["extraDrills"] = [
                dict(
                    trial=r["trial"],
                    seconds=r["seconds"],
                    cpuSeconds=r["cpuSeconds"],
                    peakBytes=r["peak"],
                    processHighWater=r["processHighWater"],
                    steady=r["steady"],
                    designLimitSeconds=r["events"][2]["seconds"],
                )
                for r in records[31:]
            ]
    if name != "D" and "ready" in records[0]:
        result["readiness"] = aggregate(r["ready"] for r in timed)
        if result["readiness"]["p95"] > 5:
            failures.append("readiness")
        if max(r["empty"] for r in records) > 10 * MIB:
            failures.append("empty")
    if name == "legacy":
        transient = max(
            max(
                row["peak"].get("total", 0),
                sum(
                    row["peak"].get(k, 0)
                    for k in ("objects", "staging", "scratch", "catalog.sqlite", "catalog.sqlite-journal")
                ),
            )
            for row in records
        )
        result["conservativeDiskPeak"] = transient
        if transient > 96 * MIB:
            failures.append("disk")
    if any("admission" in r for r in records):
        result["admission"] = admission(name, profile, records, failures)
    result["exceeded"] = failures
    return result


def admission(name, profile, records, failures):
    """Compare requested worker limits with the observed peaks of the full journey."""
    light = name in ("A", "legacy", "near-limit")
    assert profile in ("small", "laptop")
    budget = dict(
        memoryMiB=320 if light else 704,
        bufferMiB=0 if light else 192,
        scratchBytes=MIB * (64 if light else 512 if profile == "small" else 1024),
        deadlineSeconds=90 if profile == "small" else 120,
    )
    assert all(r["admission"] == budget for r in records)
    workers = []
    groups = []
    limit = budget["memoryMiB"] * MIB
    for r in records:
        peak = r["peak"]
        measured = peak["worker"]
        assert measured > 0
        if profile == "small":
            assert peak["workerHighWater"] > 0 and peak["cgroupPeak"] > 0
            measured = max(measured, peak["workerHighWater"])
            groups.append(peak["cgroupPeak"] / MIB / 1024)
        workers.append(measured / limit)
        assert r["free"] > 0
    if max(workers) > 1:
        failures.append("worker")
    if any("scratch" not in r["peak"] for r in records):
        failures.append("missing disk samples")
    elif any(r["peak"]["scratch"] > budget["scratchBytes"] for r in records):
        failures.append("scratch")
    return dict(
        budget=budget,
        workerFraction=aggregate(workers),
        cgroupFraction=aggregate(groups) if groups else None,
        minimumFreeBytes=min(r["free"] for r in records),
    )


def check_charge(row):
    """Check stage samples as well as the fresh cgroup's lifetime peak."""
    stages = ["source", "upload", "validate", "designLimit", "filter", "group", "sort", "finish"]
    assert set(row["charges"]) == set(stages)
    peak = 0
    at_limit = None
    previous = {"high": 0, "max": 0}
    large = row.get("profile") == "large"
    keys = {"cpuQuota", "cpuPeriod", "affinity"}
    measured = large or any(keys.intersection(item) for item in row["charges"].values())
    cpu = None
    for name in stages:
        sample = row["charges"][name]
        assert size(sample["limit"]) == (8 if large else 1) * 2**30
        assert size(sample["current"]) <= size(sample["peak"])
        assert peak <= sample["peak"] <= sample["limit"]
        if at_limit is None and sample["peak"] == sample["limit"]:
            at_limit = name
        if measured:
            cpus = 4 if large else 2
            assert size(sample["cpuQuota"]) == cpus * size(sample["cpuPeriod"])
            assert size(sample["affinity"]) >= cpus
            observed = {key: sample[key] for key in sorted(keys)}
            assert cpu is None or cpu == observed
            cpu = observed
        counters = sample["events"]
        assert set(counters) == {"max", "high", "oom", "oom_kill"}
        for event, last in previous.items():
            previous[event] = size(counters[event], last)
        for event in ("oom", "oom_kill"):
            assert size(sample["events"][event], 0) == 0
        for key in ("anon", "file", "file_dirty", "file_writeback", "kernel"):
            size(sample["memory"][key], 0)
        peak = sample["peak"]
    assert peak == size(row["peak"]["cgroupPeak"])
    return cpu, at_limit, previous


def pressure(records):
    # The parent lasts across all trials. The container cgroup is new each time.
    keys = {"reclaimBytes", "reclaimEvents", "reclaimBefore"}
    reclaim = any(keys.intersection(r) for r in records)
    paired = any("reclaimBefore" in r for r in records)
    idle = []
    charged = reclaim or any("charges" in r or "cgroupPeak" in r["peak"] for r in records)
    result = {}
    if charged:
        ceiling = size(records[0]["charges"]["source"]["limit"])
        counts = {}
        report = dict(
            limitBytes=ceiling,
            minimumHeadroomBytes=ceiling,
            firstAtLimit=counts,
            highEvents=0,
            maxEvents=0,
        )
        result["cgroup"] = report
    previous = None
    for row in records:
        if charged:
            cpu, first, totals = check_charge(row)
            # Old series omitted CPU controls throughout. A partial record
            # cannot establish a common limit, even when ratios agree.
            assert report.setdefault("cpu", cpu) == cpu
            if first:
                counts[first] = counts.get(first, 0) + 1
            report["minimumHeadroomBytes"] = min(
                report["minimumHeadroomBytes"], ceiling - row["peak"]["cgroupPeak"]
            )
            # Each check reads cumulative counters for the same trial.
            # Only the last reading contributes to the series total.
            report["highEvents"] += totals["high"]
            report["maxEvents"] += totals["max"]
        if reclaim:
            assert size(row["reclaimBytes"]) == 896 * MIB
            count = size(row["reclaimEvents"], 0)
            if previous is not None:
                assert count >= previous
            if paired:
                assert "reclaimBefore" in row
                before = size(row["reclaimBefore"], 0)
                assert before <= count
                if previous is not None:
                    assert before == previous
                if count == before:
                    idle.append(row["trial"])
            previous = count
    if reclaim:
        # Report each missing increase, including a warm-up. Without an
        # increase we cannot claim to have exercised the parent pressure limit.
        assert not idle, ("No new high event", idle)
        result["reclaim"] = dict(highBytes=896 * MIB, finalHighEvents=previous)
    return result


def spill(records, *, require_drills=False):
    extended = len(records) == 34 and records[0]["profile"] == "large"
    if require_drills:
        assert extended, "Expected one warm-up, 30 large trials and three additional drills"
    assert records and all("failed" not in row for row in records)
    if len(records) == 3:
        # Two archived drills predate full timing series. Recognize only
        # these exact observations, never an interrupted or shortened run.
        packed = json.dumps(records, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        assert hashlib.sha256(packed).hexdigest() in {
            "2ff6c04d7de0d53d8a60376d3c152cf13c4286ed0d805374093666f9fc30c909",
            "6af164c36a65114ba02cebbb09ac2cfe7316c4bb899e9dbd696f8ae3ebff0cb0",
        }
    else:
        assert len(records) == 31 or extended
        if records[0]["profile"] == "large":
            assert all("instruments" in r and "binary" in r for r in records)
    if any("binary" in r or "image" in r or "instruments" in r for r in records):
        keys = ["binary", "instruments"]
        if any("charges" in r or "image" in r for r in records):
            keys.append("image")
            assert all("charges" in r for r in records)
        for name in keys:
            assert re.fullmatch("[a-f0-9]{64}", records[0][name])
            assert len({r[name] for r in records}) == 1
        if any("reclaimBytes" in r for r in records):
            assert all("reclaimBefore" in r for r in records)
    combined = []
    names = ["upload", "validate", "designLimit", "filter", "group", "sort"]
    for row in records:
        profile = row["profile"]
        assert profile in ("laptop", "large")
        assert profile == records[0]["profile"]
        source = json.loads((root / ("spill-bytes-" + profile + ".json")).read_bytes())
        assert size(row["sourceBytes"]) == source["sourceBytes"] and row["raw"] == source["raw"]
        assert size(row["free"]) >= (33 if profile == "large" else 5) * 2**30
        if profile == "large":
            assert not {"reclaimBefore", "reclaimEvents", "reclaimBytes"}.intersection(row)
        assert [s["stage"] for s in row["events"]] == names
        stages = {item["stage"]: item for item in row["events"]}
        assert all(number(s["seconds"]) > 0 for s in stages.values())
        assert all(number(t) > 0 for t in row["seconds"].values())
        assert row["seconds"] == {
            name: stage["seconds"] for name, stage in stages.items() if name != "designLimit"
        }
        assert row["withinTarget"] is (
            max(row["seconds"].values()) <= (540 if profile == "large" else 110)
        )
        assert size(row["processHighWater"]) and number(row["cpuSeconds"]) > 0
        size(row["steady"])
        peak = row["peak"]
        assert size(peak["worker"]) <= size(peak["rss"])
        assert size(peak["spill"]) <= size(peak["scratch"]) <= size(peak["total"])
        assert stages["designLimit"]["code"] == "DESIGN_LIMIT"
        ref = "spill-large.json" if row["profile"] == "large" else "spill.json"
        for name, expect in json.loads((root / ref).read_text()).items():
            assert all(
                type(stages[name][k]) is type(v) and stages[name][k] == v for k, v in expect.items()
            )
        assert row["clean"] is True
        combined.append(dict(row, core=stages["sort"]["typed"], source=row["raw"]))
    result = summarize("D", combined)
    # Check the warm-up, timed sample and any further drills together.
    # A new trial number alone does not turn an old observation into a run.
    signatures = {(r["cpuSeconds"], *(x["seconds"] for x in r["events"])) for r in records}
    assert len(signatures) == len(records), "Repeated spill timings"
    limit = 540 if profile == "large" else 110
    if any(row["events"][2]["seconds"] > limit for row in records):
        result["exceeded"].append("design refusal")
    result.update(pressure(records))
    return result


def service_window(records):
    # Older recorded trials predate the nanosecond sampling window.
    if any("elapsedNs" in r or "samples" in r for r in records):
        from service_meter import validate

        for record in records:
            validate(record)


def linux_idle(measurement, resources):
    """Derive the five-minute observation from service counters, without process IDs."""
    assert set(measurement) == {"readings"}
    samples = measurement["readings"]
    assert type(samples) is list and len(samples) == 301
    last, used, gap, peak, charged = 0, 0, 0, 0, 0
    for i, row in enumerate(samples):
        assert type(row) is list and len(row) == 5
        elapsed, cpu, rss, memory, workers = row
        assert size(workers, 0) == 0
        assert size(elapsed, 0) >= last and size(cpu, 0) >= used
        if i:
            assert elapsed - last >= 10**9
            gap = max(gap, elapsed - last)
        else:
            assert elapsed == cpu == 0
        last, used = elapsed, cpu
        peak = max(peak, size(rss))
        charged = max(charged, size(memory))
    assert 300 * 10**9 <= last <= size(resources["elapsedNs"])
    assert used <= size(resources["cpuUs"]) - size(resources["cpuStartUs"], 0)
    assert charged <= size(resources["cgroupPeak"])
    return dict(
        interval=last / 1e9,
        rss=rss,
        cgroup=memory,
        cpuSeconds=used / 1e6,
        fraction=(used / 1e6) / (last / 1e9),
        samples=len(samples),
        workers=0,
        peakRSS=peak,
        peakCgroup=charged,
        maxGapNs=gap,
    )


def cold(records):
    # Order matters. The idle measurement belongs to the last running service.
    assert len(records) == 42
    launches = records[:40:2]
    meters = records[1:39:2] + [records[40]]
    assert [r["launch"] for r in launches] == list(range(1, 21))
    assert all(type(r["launch"]) is int for r in launches)
    assert all(set(row) == {"resources"} for row in meters)
    assert set(records[39]) == {"idle"}
    resources = [row["resources"] for row in meters]
    idle = records[39]["idle"]

    assert all(number(row["seconds"]) > 0 for row in launches)
    results = aggregate(row["seconds"] for row in launches)
    assert records[-1] == dict(p95=results["p95"], max=results["maximum"])
    number(records[-1]["max"])
    number(records[-1]["p95"])
    basic = {"interval", "fraction", "cpuSeconds", "rss"}
    native = launches[0].get("platform") == "darwin-arm64"
    container = "platform" in launches[0] and not native
    if container:
        idle = linux_idle(idle, resources[-1])
    elif native:
        assert set(idle) == basic | {"samples", "workers", "peakRSS"}
    else:
        assert set(idle) == basic | {"cgroup"}
    seconds = number(idle["interval"], 300)
    assert math.isclose(number(idle["fraction"]), number(idle["cpuSeconds"]) / seconds, rel_tol=1e-12)
    idle_peak = size(idle["rss"])
    peak = dict(rss=max(size(r["rss"]) for r in resources))
    meta = {}
    if native:
        revision, binary = launches[0]["revision"], launches[0]["binary"]
        assert re.fullmatch("[0-9a-f]{40}", revision) and re.fullmatch("[0-9a-f]{64}", binary)
        meta = dict(revision=revision, binary=binary, platform="darwin-arm64", profile="laptop")
        assert all(row == dict(launch=row["launch"], seconds=row["seconds"], **meta) for row in launches)
        assert all(
            set(r) == {"rss", "cpuSeconds", "processHighWater", "empty", "free"} for r in resources
        )
        assert all(size(r["free"]) and number(r["cpuSeconds"]) > 0 for r in resources)
        assert size(idle["samples"]) >= 250 and size(idle["workers"], 0) == 0
        assert size(idle["peakRSS"]) >= idle_peak
        idle_peak = idle["peakRSS"]
        peak.update(
            empty=max(size(r["empty"]) for r in resources),
            processHighWater=max(size(r["processHighWater"]) for r in resources),
        )
        cpu = sum(r["cpuSeconds"] for r in resources)
        assert resources[-1]["cpuSeconds"] >= idle["cpuSeconds"]
    else:
        if container:
            meta = {k: launches[0][k] for k in ("revision", "binary", "image", "platform", "profile")}
            assert meta["platform"] in ("linux-amd64", "linux-arm64") and meta["profile"] == "small"
            assert re.fullmatch("[0-9a-f]{40}", meta["revision"])
            assert all(re.fullmatch("[0-9a-f]{64}", meta[k]) for k in ("binary", "image"))
            idle_peak = idle["peakRSS"]
        assert all(row == dict(launch=row["launch"], seconds=row["seconds"], **meta) for row in launches)
        service_window(resources)
        disk = ("catalog.sqlite", "catalog.sqlite-journal", "objects", "scratch", "staging")
        for row in resources:
            assert size(row["catalog.sqlite"])
            assert size(row["memory"]) <= size(row["cgroupPeak"])
            assert size(row["processes"]) and size(row["cpuUs"])
            assert number(row["duration"]) > 0
        assert size(idle["cgroup"]) <= resources[-1]["cgroupPeak"]
        assert resources[-1]["duration"] >= seconds and resources[-1]["cpuUs"] >= idle["cpuSeconds"] * 1e6
        peak.update(
            cgroupPeak=max(r["cgroupPeak"] for r in resources),
            empty=max(sum(size(r[k], 0) for k in disk) for r in resources),
        )
        cpu = sum(r["cpuUs"] for r in resources) / 1e6
    return dict(
        workload="startup",
        trials=len(launches),
        idle=idle,
        peakBytes=peak,
        cpuSeconds=round(cpu, 6),
        seconds=results,
        **meta,
        exceeded=[
            k
            for k, bad in (
                ("p95", results["p95"] > 5),
                ("idleRSS", idle_peak > 64 * MIB),
                ("idleCPU", idle["fraction"] >= 0.01),
                ("empty", peak["empty"] > 10 * MIB),
                ("cgroup", peak.get("cgroupPeak", 0) > 1024 * MIB),
                ("process", peak.get("processHighWater", 0) > 1024 * MIB),
            )
            if bad
        ],
    )


def validate_journeys(rows, *, require_current=False):
    from journey_integrity import series, unique_observations

    expected = json.loads((root / "study-bytes.json").read_bytes())
    names = ("A", "B", "legacy", "near-limit", "C", "C64")
    assert [r["workload"] for r in rows] == list(names) * 31
    revision = rows[0]["revision"]
    profile = rows[0]["profile"]
    assert profile in ("laptop", "small") and re.fullmatch("[0-9a-f]{40}", revision)
    # Only the first two historical series predate admission and worker
    # measurements. Dropping those columns must not turn into a pass.
    earlier = revision in {
        "a365502865d3f4b7e1730a3c41b4c2b7fbaa3604",
        "f301b41f1f4ad2143fdd5fef9c0ff40bbffa3f5a",
    }
    host = profile == "small"
    if host:
        service_window([x["peak"] for x in rows])
    for i, row in enumerate(rows):
        name = row["workload"]
        assert row["revision"] == revision and row["profile"] == profile
        assert type(row["trial"]) is int and row["trial"] == i // len(names)
        assert row["warmup"] is (i < len(names)) and "failed" not in row
        assert type(row["size"]) is int and expected[name] == dict(size=row["size"], source=row["source"])
        if name == "C64":
            assert row["core"] == rows[i - 1]["core"]
        for k in ("empty", "steady"):
            size(row[k])
        assert number(row["ready"]) > 0
        time = row["seconds"]
        assert set(time) == {"freeze", "fit", "answer", "export", "replay", "roundTrip"}
        assert all(number(t) > 0 for t in time.values())
        # Six places per interval. The sum of two rounded times can
        # differ from the rounded total by at most one microsecond.
        us = {k: round(t * 1e6) for k, t in time.items()}
        assert abs(us["answer"] - us["freeze"] - us["fit"]) <= 1
        assert abs(us["roundTrip"] - us["export"] - us["replay"]) <= 1
        assert ("admission" in row) == (not earlier)
        if not earlier:
            assert all(type(v) is int for v in row["admission"].values())
        if not earlier or not host:
            size(row["free"])
        peak = row["peak"]
        for k in ("scratch", "staging"):
            size(peak[k], 0)
        size(peak["rss"])
        if not earlier or not host:
            assert size(peak["worker"]) <= peak["rss"]
        if host:
            if not earlier:
                assert size(peak["workerHighWater"]) >= peak["worker"]
            assert size(peak["memory"]) <= size(peak["cgroupPeak"])
            assert size(peak["meanMemory"]) <= peak["cgroupPeak"]
            assert number(peak["duration"]) > 0 and number(peak["meanCPU"]) > 0
            size(peak["cpuUs"])
            assert size(peak["processes"]) >= 2
            for k in ("objects", "catalog.sqlite", "catalog.sqlite-journal"):
                size(peak[k], 0)
        else:
            assert number(row["cpuSeconds"]) > 0 and size(row["processHighWater"])
            assert size(peak["spill"], 0) <= peak["scratch"] <= size(peak["total"])
    unique_observations(rows)
    series(rows, require_current=require_current)
    return names


def report(path, *, require_drills=False, require_current=False):
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    if require_current:
        assert not require_drills and rows and rows[0].get("workload") == "A"
    if require_drills:
        yield spill(rows, require_drills=True)
    elif "launch" in rows[0]:
        yield cold(rows)
    elif "status" in rows[-1]:
        from service_meter import period

        yield dict(workload="recovery", **period(rows), exceeded=[])
    elif "events" in rows[0]:
        yield spill(rows)
    else:
        for name in validate_journeys(rows, require_current=require_current):
            measurements = [row for row in rows if row["workload"] == name]
            result = summarize(name, measurements)
            if "binary" in rows[0]:
                result.update({k: rows[0][k] for k in ("binary", "target", "instruments")})
            yield result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    cli = argparse.ArgumentParser()
    cli.add_argument("path", nargs="+", type=Path)
    cli.add_argument(
        "--require-drills",
        action="store_true",
        help="Require all 34 large-table measurements in each file",
    )
    cli.add_argument(
        "--require-current",
        action="store_true",
        help="Require new journey records checked against the local measurement sources",
    )
    args = cli.parse_args()
    problems = []
    for path in args.path:
        for result in report(
            path, require_drills=args.require_drills, require_current=args.require_current
        ):
            print(json.dumps(result, separators=(",", ":")))
            problems.extend(result["exceeded"])
    if problems:
        raise SystemExit("Limits exceeded for " + ", ".join(problems))
