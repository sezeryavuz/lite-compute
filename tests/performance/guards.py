"""An archive may exceed a budget or lack measurements. Neither case is a pass."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from report import MIB, check_charge, cold, spill, summarize, validate_journeys
from spill_series import docker_command
from spill_series import main as run_spill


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


def missing_event():
    path = Path(__file__).resolve().parents[2] / "docs/evidence/reclaim-linux-4a08381.jsonl"
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    assert rows[0]["reclaimBefore"] == rows[0]["reclaimEvents"] == 0
    assert rows[-1]["reclaimEvents"] == 16237
    assert max(item["peak"]["cgroupPeak"] for item in rows) == 959651840
    assert all(item["charges"]["finish"]["events"]["max"] == 0 for item in rows)
    # Verify that we can still see the original failure. Do not drop trial 0.
    for damaged, expected in [(rows, [0]), (deepcopy(rows), [0, 18])]:
        if len(expected) == 2:
            damaged[18]["reclaimEvents"] = damaged[19]["reclaimBefore"] = damaged[18]["reclaimBefore"]
        try:
            spill(damaged)
        except AssertionError as exc:
            assert exc.args == (("No new high event", expected),), exc
        else:
            raise AssertionError("Missing reclaim event escaped review")
    gap = deepcopy(rows)
    gap[1]["reclaimBefore"] = 1
    try:
        spill(gap)
    except AssertionError as exc:
        assert not exc.args
    else:
        raise AssertionError("Counter gap after a quiet warm-up was accepted")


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
        ("reclaimBefore", float(measured[7]["reclaimBefore"])),
        ("reclaimBytes", float(896 * MIB)),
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


def large_spill_guards():
    """Exercise the ten-million-row policy with synthetic copies, never timing data."""
    for large, cpus, memory in ((False, 2, "1g"), (True, 4, "8g")):
        command = docker_command("lite-compute-dev-spill-0", large)
        for option in (
            "--network=none",
            "--pull=never",
            "--read-only",
            "--cap-drop=ALL",
            "--cgroupns=private",
            "--user=65532:65532",
            "--security-opt=no-new-privileges",
            f"--cpus={cpus}",
            f"--memory={memory}",
            f"--memory-swap={memory}",
            f"LC_LARGE_DRILL={int(large)}",
        ):
            assert command.count(option) == 1, option
        assert "--privileged" not in command
    directory = Path(__file__).resolve().parents[2] / "docs/evidence"
    archived = [
        json.loads(line)
        for line in (directory / "spill-large-mac-a14a4dd.jsonl").read_bytes().splitlines()
    ]
    assert spill(archived)["historicalDrill"] is True
    for row in archived:
        row["revision"] = "9" * 40
    series = [dict(deepcopy(archived[i % 3]), trial=i, warmup=i == 0) for i in range(31)]

    def refused(name, values):
        try:
            report = spill(values)
        except (AssertionError, KeyError):
            return
        if not report["exceeded"]:
            raise AssertionError(("Invalid large spill measurements accepted", name))

    refused("new build without a warm-up", archived)
    refused("three timed rows", series[1:4])
    refused("missing trial", series[:-1])
    refused("lost warm-up", series[1:])
    report = spill(series)
    assert report["trials"] == 30 and not report["exceeded"] and "historicalDrill" not in report
    changes = [
        lambda r: r[0].update(warmup=1),
        lambda r: r[1].update(trial=True),
        lambda r: r[2].update(warmup=True),
        lambda r: r[0].update(clean=1),
        lambda r: r[2].update(failed=False),
        lambda r: r[3].update(free=33 * 2**30 - 1),
        lambda r: r[4].update(withinTarget=1),
        lambda r: r[5].update(processHighWater=8 * 2**30 + 1),
        lambda r: r[6]["peak"].update(scratch=8 * 2**30 + 1),
        lambda r: r[7]["peak"].update(worker=True),
        lambda r: r[8].update(cpuSeconds=True),
        lambda r: r[9]["events"][2].update(seconds=True),
        lambda r: r[10].update(revision="a" * 40),
        lambda r: r[11].update(reclaimBytes=896 * MIB),
    ]
    for i, change in enumerate(changes):
        values = deepcopy(series)
        change(values)
        refused(i, values)

    for truncated in [series, series[:3]]:
        try:
            spill(truncated, require_drills=True)
        except AssertionError:
            continue
        raise AssertionError("Incomplete series counted as three extra drills")
    extra = deepcopy(series)
    for k in range(31, 34):
        r = deepcopy(series[k - 30])
        r.update(trial=k, cpuSeconds=1000 + k)
        r["events"][1]["seconds"] = r["seconds"]["validate"] = 450 + k
        r["processHighWater"] = 4 * 2**30 + k
        extra.append(r)
    details = spill(extra, require_drills=True)
    assert details["trials"] == 30 and not details["exceeded"]
    # Exercise the CLI's actual sequencing without starting a worker.
    for options, runs in ((["--large"], 34), (["--large", "--smoke"], 1)):
        with (
            patch.object(sys, "argv", ["spill_series.py", "synthetic", *options]),
            patch("spill_series.measure", side_effect=lambda args, i: extra[i]) as measure,
            patch("spill_series.spill", wraps=spill) as review,
        ):
            run_spill()
        assert [step.args[1] for step in measure.call_args_list] == list(range(runs))
        if runs == 1:
            review.assert_not_called()
        else:
            review.assert_called_once_with(extra, require_drills=True)
    assert details["seconds"] == report["seconds"] and details["cpuSeconds"] == report["cpuSeconds"]
    assert details["peakBytes"]["processHighWater"] == 4 * 2**30 + 33
    assert [v["seconds"]["validate"] for v in details["extraDrills"]] == [481, 482, 483]
    assert [v["trial"] for v in details["extraDrills"]] == [31, 32, 33]
    assert [v["cpuSeconds"] for v in details["extraDrills"]] == [1031, 1032, 1033]
    for wrong in [
        extra[:-1],
        extra[:-2],
        extra + [extra[-1]],
        extra[:33] + [dict(extra[0], trial=33, warmup=False)],
        extra[:33] + [dict(extra[31], trial=33)],
    ]:
        refused("extra trial count or copy", wrong)
    for index, fault in enumerate(
        (
            lambda x: x[31].update(warmup=True),
            lambda x: x[32].update(revision="a" * 40),
            lambda x: x[33].update(binary="1" * 64),
            lambda x: x[31].update(instruments="7" * 64),
            lambda x: x[33].update(clean=False),
            lambda x: x[31].update(steady=201 * 2**30),
            lambda x: x[32]["peak"].update(rss=8 * 2**30 + 1),
            lambda x: x[33]["peak"].update(scratch=8 * 2**30 + 1),
            lambda x: x[31]["events"][4].update(typed="0" * 64),
            lambda x: x[33]["events"][2].update(seconds=540.00000001),
            lambda x: x[20]["events"][2].update(seconds=540.00000001),
        )
    ):
        values = deepcopy(extra)
        fault(values)
        refused(("drill", index), values)
    extra[33]["events"][2]["seconds"] = 540
    assert not spill(extra)["exceeded"]
    extra[33]["events"][3]["seconds"] = extra[33]["seconds"]["filter"] = 540.0001
    extra[33]["withinTarget"] = False
    refused("extra filter over deadline", extra)

    sample = deepcopy(series)
    sample[0]["peak"]["scratch"] = 8 * 2**30
    sample[0]["processHighWater"] = 8 * 2**30
    assert not spill(sample)["exceeded"]
    sample[12]["events"][-1]["seconds"] = sample[12]["seconds"]["sort"] = 540
    assert not spill(sample)["exceeded"]
    sample[12]["events"][-1]["seconds"] = sample[12]["seconds"]["sort"] = 540.0000001
    sample[12]["withinTarget"] = False
    refused("single stage over 540 seconds", sample)

    stages = ("source", "upload", "validate", "designLimit", "filter", "group", "sort", "finish")
    for row in series:
        row.update(image="4" * 64, charges={})
        row["peak"]["cgroupPeak"] = 8 * 2**30
        for name in stages:
            row["charges"][name] = dict(
                limit=8 * 2**30,
                current=1024 * MIB,
                peak=8 * 2**30,
                cpuQuota=400000,
                cpuPeriod=100000,
                affinity=4,
                events=dict(oom=0, oom_kill=0),
                memory=dict(anon=80 * MIB, file=47 * MIB, file_dirty=0, file_writeback=0, kernel=MIB),
            )
    assert not spill(series)["exceeded"]
    for key, limit in (
        ("cpuPeriod", 99999),
        ("cpuQuota", 0),
        ("affinity", 3),
        ("limit", 2**30),
        ("current", True),
        ("peak", 8 * 2**30 + 1),
    ):
        values = deepcopy(series)
        values[4]["charges"]["source"][key] = limit
        refused(key, values)
    del series[0]["charges"]["sort"]["cpuQuota"]
    refused("missing cpu quota", series)
    print("Large study timing sample, three extra drills, exact limits and private cgroup checks passed")


def cold_guards():
    path = Path(__file__).resolve().parents[2] / "docs/evidence/cold-08612c0.jsonl"
    series = [json.loads(line) for line in path.read_bytes().splitlines()]
    assert not cold(series)["exceeded"]
    for damage in (
        lambda r: r[-3]["idle"].update(cpuSeconds=299),
        lambda r: r[-3]["idle"].update(rss=0),
        lambda r: r[-3]["idle"].update(interval=float("inf")),
        lambda r: r[-3]["idle"].update(cpuSeconds=False, fraction=0),
        lambda r: r[-1].update(max=1),
        lambda r: r.insert(1, r[1]),
        lambda r: r.__delitem__(slice(1, 39, 2)),
        lambda r: r[7]["resources"].pop("cgroupPeak"),
        lambda r: r[1]["resources"].update(cpuUs=0),
        lambda r: r[5]["resources"].update(scratch=-1),
        lambda r: r[0].update(launch=True),
        lambda r: r[18].update(seconds=float("nan")),
    ):
        bad = deepcopy(series)
        damage(bad)
        try:
            cold(bad)
        except (KeyError, AssertionError):
            continue
        raise AssertionError("Invalid startup series accepted")

    limit = deepcopy(series)
    limit[1]["resources"].update(
        cgroupPeak=1024 * MIB, **{"catalog.sqlite": 10 * MIB, "scratch": 0, "catalog.sqlite-journal": 0}
    )
    limit[-3]["idle"]["rss"] = 64 * MIB
    assert not cold(limit)["exceeded"]
    limit[1]["resources"].update(cgroupPeak=1024 * MIB + 1, scratch=1)
    limit[-3]["idle"]["rss"] += 1
    assert cold(limit)["exceeded"] == ["idleRSS", "empty", "cgroup"]

    mac = []
    for n in range(1, 21):
        mac.append(
            dict(
                launch=n,
                seconds=0.5,
                binary="f" * 64,
                revision="a" * 40,
                platform="darwin-arm64",
                profile="laptop",
            )
        )
        if n == 20:
            mac.append(
                dict(
                    idle=dict(
                        interval=300,
                        rss=MIB,
                        peakRSS=2 * MIB,
                        samples=301,
                        workers=0,
                        cpuSeconds=3,
                        fraction=0.01,
                    )
                )
            )
        mac.append(
            dict(
                resources=dict(
                    cpuSeconds=4, processHighWater=40 * MIB, rss=2 * MIB, empty=MIB, free=10 * 1024 * MIB
                )
            )
        )
    mac.append(dict(p95=0.5, max=0.5))
    assert cold(mac)["exceeded"] == ["idleCPU"]
    mac[-3]["idle"].update(cpuSeconds=0.3, fraction=0.001)
    assert not cold(mac)["exceeded"]
    for idx, field, value in (
        (4, "binary", "0" * 64),
        (16, "profile", "large"),
        (39, "samples", 2),
        (39, "workers", 1),
        (3, "free", 0),
    ):
        bad = deepcopy(mac)
        item = bad[idx]
        item.get("idle", item.get("resources", item))[field] = value
        try:
            cold(bad)
        except (KeyError, AssertionError):
            continue
        raise AssertionError("Invalid native launch accepted")


def journey_guards():
    directory = Path(__file__).resolve().parents[2] / "docs/evidence"

    def read(platform):
        p = directory / ("run-" + platform + "-4cfe54a.jsonl")
        return [json.loads(line) for line in p.read_bytes().splitlines()]

    rows = read("linux")
    names = validate_journeys(rows)

    def reject(records, mutations):
        for mutate in mutations:
            damaged = deepcopy(records)
            mutate(damaged)
            try:
                validate_journeys(damaged)
            except (KeyError, AssertionError):
                continue
            raise AssertionError("Invalid journey evidence accepted")
        return len(mutations)

    count = reject(
        rows,
        (
            lambda seq: [r.update(revision="a" * 40) for r in seq if r["workload"] == "A"],
            lambda seq: [r.update(source="1" * 64) for r in seq if r["workload"] == "B"],
            lambda seq: seq[1].update(size=9),
            lambda seq: [r.pop("admission") for r in seq],
            lambda seq: seq[0]["peak"].update(cpuUs=-1),
            lambda seq: seq[0].update(ready=float("nan")),
            lambda seq: seq[1]["peak"].update(scratch=-5),
            lambda seq: seq[1]["seconds"].update(answer=0.001),
            lambda seq: [r["seconds"].pop("export") for r in seq],
            lambda seq: seq[0].update(warmup=1),
            lambda seq: seq[0].update(trial=False),
            lambda seq: seq.insert(0, seq.pop(1)),
            lambda seq: seq[-1]["seconds"].update(replay=0),
            lambda seq: seq[-1]["peak"].update(workerHighWater=2),
            lambda seq: seq[-1]["peak"].update(processes=1),
            lambda seq: seq[-1].update(core="0" * 64),
            lambda seq: seq[4].update(free=False),
        ),
    )
    native = read("mac")
    assert validate_journeys(native) == names
    count += reject(
        native,
        (
            lambda seq: seq[0].update(processHighWater=0),
            lambda seq: seq[1].update(cpuSeconds=float("inf")),
            lambda seq: seq[2]["peak"].update(total=-1),
            lambda seq: seq[3]["peak"].update(spill=2**30),
        ),
    )
    a = [r for r in rows if r["workload"] == "A"]
    a[0]["empty"] = 10 * MIB
    a[-1]["ready"] = 6
    assert summarize("A", a)["exceeded"] == []
    a[0]["empty"] += 1
    a[-2]["ready"] = 5.000001
    assert summarize("A", a)["exceeded"] == ["readiness", "empty"]
    print(count, "invalid journey records and two performance limits checked")


def run():
    journey_guards()
    cold_guards()
    charges()
    spill_guards()
    large_spill_guards()
    missing_event()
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
