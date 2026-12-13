"""Recompute bounded synthetic benchmark summaries without application imports."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
import re
import statistics
from pathlib import Path

MIB = 2**20
root = Path(__file__).resolve().parents[2] / "testdata"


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
    assert len({row["source"] for row in records}) == 1
    assert len({row["core"] for row in records}) == 1
    assert all(re.fullmatch("[a-f0-9]{64}", records[0][k]) for k in ("source", "core"))
    profile = records[0]["profile"]
    if name == "A":
        ref = json.loads((root / "vectors.json").read_bytes())
        assert records[0]["source"] == ref["raw"][0] and records[0]["core"] == ref["core"][0]
    if name in {"legacy", "near-limit"}:
        assert records[0]["core"] == json.loads((root / "legacy.json").read_bytes())["digest"]
    if profile == "large":
        assert [r["trial"] for r in records] == [1, 2, 3]
        timed = records
    else:
        assert [r["trial"] for r in records] == list(range(31))
        assert all(r["warmup"] == (r["trial"] == 0) for r in records)
        timed = records[1:]
    result = dict(
        workload=name, trials=len(timed), errors=0, profile=profile, revision=records[0]["revision"]
    )
    keys = set(records[0]["seconds"])
    assert all(row["seconds"].keys() == keys for row in records)
    timing = {key: aggregate(row["seconds"][key] for row in timed) for key in sorted(keys)}
    result["seconds"] = timing
    result["cpuSeconds"] = round(
        sum(row["cpuSeconds"] if "cpuSeconds" in row else row["peak"]["cpuUs"] / 1e6 for row in timed), 5
    )
    peaks = {
        key: max(r["peak"].get(key, 0) for r in records)
        for key in ("rss", "total", "scratch", "staging", "objects", "cgroupPeak", "spill")
    }
    peaks.update(
        steady=max(r["steady"] for r in records),
        workerHighWater=max(r.get("processHighWater", 0) for r in records),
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
    if peaks["rss"] > MIB * {"A": 128, "B": 512, "legacy": 384, "C": 768, "C64": 768}.get(name, ceiling):
        failures.append("rss")
    if profile == "small" and not 0 < peaks["cgroupPeak"] <= ceiling * MIB:
        failures.append("cgroup")
    if peaks["steady"] > MIB * {"legacy": 32, "C": 100, "C64": 100}.get(name, 204800):
        failures.append("steady")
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
    result["exceeded"] = failures
    return result


def spill(records):
    combined = []
    for row in records:
        stages = {item["stage"]: item for item in row["events"]}
        assert stages["designLimit"]["code"] == "DESIGN_LIMIT"
        ref = "spill-large.json" if row["profile"] == "large" else "spill.json"
        for name, expect in json.loads((root / ref).read_text()).items():
            assert all(stages[name][k] == v for k, v in expect.items())
        assert row["clean"] and row["peak"]["spill"] > 0
        combined.append(dict(row, core=stages["sort"]["typed"], source=row["raw"]))
    return summarize("D", combined)


def cold(records):
    launches = [row for row in records if "launch" in row]
    assert [row["launch"] for row in launches] == list(range(1, 21))
    results = aggregate(row["seconds"] for row in launches)
    assert results["p95"] == records[-1]["p95"]
    (idle,) = [row["idle"] for row in records if "idle" in row]
    assert idle["interval"] >= 300
    return dict(
        workload="startup",
        trials=len(launches),
        idle=idle,
        seconds=results,
        exceeded=[
            k
            for k, bad in (
                ("p95", results["p95"] > 5),
                ("idleRSS", idle["rss"] > 64 * MIB),
                ("idleCPU", idle["fraction"] >= 0.01),
            )
            if bad
        ],
    )


def report(path):
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    if "launch" in rows[0]:
        yield cold(rows)
    elif "events" in rows[0]:
        yield spill(rows)
    else:
        names = ["A", "B", "legacy", "near-limit", "C", "C64"]
        assert len(rows) == 31 * len(names)
        for name in names:
            yield summarize(name, [row for row in rows if row["workload"] == name])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("path", nargs="+", type=Path)
    problems = []
    for path in cli.parse_args().path:
        for result in report(path):
            print(json.dumps(result, separators=(",", ":")))
            problems.extend(result["exceeded"])
    if problems:
        raise SystemExit("Limits exceeded for " + ", ".join(problems))
