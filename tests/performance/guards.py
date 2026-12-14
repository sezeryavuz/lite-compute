"""An archive may exceed a budget or lack measurements. Neither case is a pass."""

# SPDX-License-Identifier: Apache-2.0
import json
from copy import deepcopy
from pathlib import Path

from report import MIB, check_charge, spill, summarize


def fixture():
    return [
        dict(
            workload="B",
            profile="small",
            revision="0" * 40,
            source="a" * 64,
            core="b" * 64,
            trial=n,
            warmup=n == 0,
            steady=MIB,
            free=3 * 2**30,
            admission=dict(memoryMiB=704, bufferMiB=192, scratchBytes=512 * MIB, deadlineSeconds=90),
            seconds=dict(answer=1 if n != 30 else 18),
            peak=dict(
                worker=125 * MIB,
                workerHighWater=129 * MIB,
                cgroupPeak=192 * MIB,
                rss=141 * MIB,
                scratch=7 * MIB,
                cpuUs=490000,
            ),
        )
        for n in range(31)
    ]


def require(records, field, value, expected):
    altered = deepcopy(records)
    altered[0]["peak"][field] = value
    assert expected in summarize("B", altered)["exceeded"]


def charges():
    row = dict(charges={}, peak=dict(cgroupPeak=2**30))
    for name in ("source", "upload", "validate", "designLimit", "filter", "group", "sort", "finish"):
        row["charges"][name] = dict(
            limit=2**30,
            current=128 * MIB,
            peak=2**30,
            events=dict(oom=0, oom_kill=0),
            memory=dict(anon=80 * MIB, file=47 * MIB, file_dirty=0, file_writeback=0, kernel=MIB),
        )
    check_charge(row)
    for fault in ("absent", "maximum", "peak", "oom", "oom_kill", "regression", "accounting"):
        copy = deepcopy(row)
        charge = copy["charges"]["sort"]
        if fault == "absent":
            del copy["charges"]["validate"]
        elif fault == "maximum":
            charge["limit"] += 1
        elif fault == "peak":
            charge["peak"] += 1
        elif fault == "accounting":
            copy["peak"]["cgroupPeak"] -= 1
        elif fault == "regression":
            charge["peak"] -= 1
        else:
            charge["events"][fault] = 1
        try:
            check_charge(copy)
        except AssertionError:
            continue
        raise AssertionError("Invalid cgroup measurement accepted")


def spill_guards():
    path = Path(__file__).resolve().parents[2] / "docs/evidence/spill-linux-96218f9.jsonl"
    series = [json.loads(line) for line in path.read_bytes().splitlines()]
    assert spill(series)["reclaim"] == dict(highBytes=896 * MIB, finalHighEvents=210863)
    measured = deepcopy(series)
    before = 0
    for row in measured:
        row.update(binary="1" * 64, image="2" * 64, instruments="3" * 64, reclaimBefore=before)
        before = row["reclaimEvents"]
    assert spill(measured) == spill(series)
    for name, value in (
        ("binary", "d" * 64),
        ("image", "x"),
        ("instruments", "4" * 64),
        ("reclaimBefore", 1),
    ):
        damaged = deepcopy(measured)
        damaged[7][name] = value
        try:
            spill(damaged)
        except AssertionError:
            continue
        raise AssertionError(("Mixed observations accepted", name))
    for fault in (
        "charges",
        "cgroupPeak",
        "reclaimEvents",
        "reclaimBytes",
        "regression",
        "raw",
        "sourceBytes",
        "mixed",
        "time",
        "duplicate",
        "absent",
        "scratch",
        "worker",
        "zero",
        "space",
        "memory",
    ):
        copy = deepcopy(series)
        row = copy[4]
        if fault in ("charges", "reclaimEvents", "reclaimBytes"):
            del row[fault]
        elif fault in ("worker", "cgroupPeak", "scratch"):
            row["peak"][fault] = 0
        elif fault == "regression":
            row["reclaimEvents"] = copy[3]["reclaimEvents"] - 1
        elif fault == "mixed":
            row["profile"] = "large"
        elif fault == "raw":
            for r in copy:
                r["raw"] = "f" * 64
        elif fault == "sourceBytes":
            row["sourceBytes"] -= 1
        elif fault == "time":
            row["seconds"]["filter"] /= 2
        elif fault == "zero":
            row["events"][2]["seconds"] = 0
        elif fault == "duplicate":
            row["events"].append(row["events"][-1])
        elif fault == "absent":
            row["events"].pop()
        elif fault == "space":
            row["free"] = 5 * 2**30 - 1
        elif fault == "memory":
            row["reclaimBytes"] += 1
        try:
            spill(copy)
        except (KeyError, AssertionError):
            continue
        raise AssertionError(("Invalid spill series accepted", fault))


def run():
    charges()
    spill_guards()
    records = fixture()
    baseline = summarize("B", records)
    assert baseline["exceeded"] == []
    assert baseline["seconds"]["answer"] == dict(median=1, p95=1, maximum=18)
    assert baseline["admission"]["workerFraction"]["maximum"] == round(129 / 704, 6)
    assert baseline["admission"]["cgroupFraction"]["maximum"] == 192 / 1024
    # Resource limits apply even to the warm-up. Exactly at the ceiling is valid.
    edge = deepcopy(records)
    edge[0]["peak"].update(workerHighWater=704 * MIB, cgroupPeak=1024 * MIB, scratch=512 * MIB)
    assert not summarize("B", edge)["exceeded"]
    require(records, "workerHighWater", 704 * MIB + 1, "worker")
    require(records, "cgroupPeak", 1024 * MIB + 1, "cgroup")
    require(records, "scratch", 512 * MIB + 1, "scratch")
    absent = deepcopy(records)
    del absent[-1]["peak"]["scratch"]
    assert "missing disk samples" in summarize("B", absent)["exceeded"]
    slow = deepcopy(records)
    slow[1]["seconds"]["answer"] = 15.001
    assert summarize("B", slow)["exceeded"] == ["answer"]
    for key in ("worker", "workerHighWater", "cgroupPeak", "bufferMiB"):
        bad = deepcopy(records)
        row = bad[1]["admission" if key == "bufferMiB" else "peak"]
        if key == "bufferMiB":
            row[key] = 193
        else:
            del row[key]
        try:
            summarize("B", bad)
        except (KeyError, AssertionError):
            continue
        raise AssertionError("Missing or incompatible measurement accepted")
    print("Worker, cgroup, scratch and nearest-rank performance gates tested")


if __name__ == "__main__":
    run()
