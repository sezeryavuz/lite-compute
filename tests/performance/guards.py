"""An archive may exceed a budget or lack measurements. Neither case is a pass."""

# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy

from report import MIB, check_charge, summarize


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


def run():
    charges()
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
