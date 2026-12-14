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
            events=dict(high=0, max=0, oom=0, oom_kill=0),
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


def measured_limits():
    path = Path(__file__).resolve().parents[2] / "docs/evidence/spill-raw-linux-6b939a1.jsonl"
    older = [json.loads(line) for line in path.read_bytes().splitlines()]
    series = deepcopy(older)
    cpu = dict(cpuPeriod=100000, cpuQuota=200000, affinity=3)
    for row in series:
        for charge in row["charges"].values():
            charge.update(cpu)

    # Start, stage, and full-trial substitutions must not disappear in
    # summary statistics. Event counters reset only between fresh trials.
    def changed(i, stage, **values):
        copy = deepcopy(series)
        copy[i]["charges"][stage].update(values)
        return copy

    damaged = []
    for key in ("high", "max"):
        for value in (-1, 0.0, False, 1000000000):
            copy = deepcopy(series)
            copy[0]["charges"]["upload"]["events"][key] = value
            damaged.append(copy)
    for key in ("high", "max", "oom", "oom_kill"):
        copy = deepcopy(series)
        del copy[30]["charges"]["finish"]["events"][key]
        damaged.append(copy)
    for key in ("cpuPeriod", "cpuQuota", "affinity"):
        copy = deepcopy(series)
        del copy[5]["charges"]["filter"][key]
        damaged.append(copy)
    copy = deepcopy(series)
    copy[0]["charges"]["upload"] = deepcopy(older[0]["charges"]["upload"])
    damaged.append(copy)
    damaged.append(series[:7] + older[7:])
    damaged.append(changed(1, "sort", cpuQuota=100000, cpuPeriod=50000))
    damaged.append(changed(2, "group", affinity=4))
    damaged.append(changed(3, "source", peak=float(series[3]["charges"]["source"]["peak"])))
    for index, sample in enumerate(damaged):
        try:
            spill(sample)
        except (KeyError, AssertionError):
            continue
        raise AssertionError(("Invalid pressure sample accepted", index))
    details = dict(
        limitBytes=2**30,
        minimumHeadroomBytes=0,
        firstAtLimit={"sort": 29},
        highEvents=0,
        maxEvents=16138,
    )
    assert spill(older)["cgroup"] == dict(details, cpu=None)
    assert spill(series)["cgroup"] == dict(details, cpu=cpu)
    print(len(damaged), "inconsistent CPU, peak and event readings refused")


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
    series = [
        dict(deepcopy(archived[i % 3]), trial=i, warmup=i == 0, cpuSeconds=700 + i) for i in range(31)
    ]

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
    # A correct number of rows is insufficient if a timed trial was
    # copied and renumbered. Include copies from the warm-up as well.
    for source in (0, 17):
        values = deepcopy(series)
        values[30] = dict(deepcopy(series[source]), trial=30, warmup=False)
        refused(("copied into timed sample", source), values)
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
        extra[:30] + [dict(extra[16], trial=30)] + extra[31:],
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
                events=dict(high=0, max=0, oom=0, oom_kill=0),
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


def linux_cold_guards():
    path = Path(__file__).resolve().parents[2] / "docs/evidence/cold-6b939a1.jsonl"
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]

    def refused(series):
        try:
            cold(series)
        except (KeyError, AssertionError, ValueError):
            return
        raise AssertionError("Unexpected or contradictory idle measurement accepted")

    for k, v in (("peakRSS", 64 * MIB + 1), ("workers", 1), ("samples", 1), ("extra", "synthetic")):
        changed = deepcopy(rows)
        changed[-3]["idle"][k] = v
        refused(changed)
    for i in range(0, 40, 2):
        rows[i].update(
            platform="linux-arm64", profile="small", revision="c" * 40, binary="f" * 64, image="e" * 64
        )
    # One second per observation with 300 microseconds of service CPU.
    trace = [[i * 10**9, i * 300, 22 * MIB, 21 * MIB, 0] for i in range(301)]
    trace[123][2] = 64 * MIB
    trace[17][3] = 25 * MIB
    rows[-3]["idle"] = {"readings": trace}
    result = cold(rows)
    assert not result["exceeded"] and result["platform"] == "linux-arm64"
    assert result["idle"] == dict(
        interval=300,
        rss=22 * MIB,
        cgroup=21 * MIB,
        cpuSeconds=0.09,
        fraction=0.09 / 300,
        samples=301,
        workers=0,
        peakRSS=64 * MIB,
        peakCgroup=25 * MIB,
        maxGapNs=10**9,
    )
    trace[123][2] += 1
    assert cold(rows)["exceeded"] == ["idleRSS"]
    trace[123][2] -= 1
    for change in [
        lambda r: r[0].pop("image"),
        lambda r: r[16].update(binary="0" * 64),
        lambda r: r[14].update(image="0" * 64),
        lambda r: r[20].update(profile="laptop"),
        lambda r: r[22].update(revision="0" * 40),
        lambda r: r[30].update(platform="linux-amd64"),
        lambda r: r[-3]["idle"].update(cpuSeconds=0),
        lambda r: r[-3]["idle"]["readings"].pop(90),
        lambda r: r[-3]["idle"]["readings"][45].pop(),
    ]:
        changed = deepcopy(rows)
        change(changed)
        refused(changed)

    for i, field, value in [
        (0, 0, 1),
        (0, 1, 1),
        (1, 0, 0),
        (2, 0, 10**9 + 1),
        (8, 1, 1),
        (17, 3, 128 * MIB),
        (30, 2, 0),
        (50, 0, False),
        (110, 1, 0.0),
        (100, 4, 1),
        (133, 4, False),
        (300, 0, 300 * 10**9 - 1),
        (300, 0, 310 * 10**9),
        (300, 1, 6000000),
    ]:
        changed = deepcopy(rows)
        changed[-3]["idle"]["readings"][i][field] = value
        refused(changed)
    print("Checked 301 idle samples, a one-byte RSS excess and 27 changed startup records")


def cold_guards():
    linux_cold_guards()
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


def high_water_limits():
    """Any single process can independently demonstrate excess tree RSS."""
    directory = Path(__file__).resolve().parents[2] / "docs/evidence"
    limits = {"A": 128, "B": 512, "legacy": 384, "near-limit": 1024, "C": 768, "C64": 768}
    checked = 0
    for platform in ("linux", "mac"):
        path = directory / f"run-{platform}-6b939a1.jsonl"
        rows = [json.loads(line) for line in path.read_bytes().splitlines()]
        for name, mib in limits.items():
            data = [row for row in rows if row["workload"] == name]
            for index in (0, 1, 30):
                for sampled in (True, False):
                    trials = deepcopy(data)
                    altered = trials[index]
                    peak = altered["peak"]
                    if sampled:
                        target, key = peak, "rss"
                    elif platform == "linux":
                        target, key = peak, "workerHighWater"
                    else:
                        target, key = altered, "processHighWater"
                    target[key] = mib * MIB
                    assert "rss" not in summarize(name, trials)["exceeded"]
                    target[key] += 1
                    assert "rss" in summarize(name, trials)["exceeded"], (name, index, key)
                    checked += 1
    print(checked, "RSS boundaries checked at sampled and process peaks on both profiles")


def historical_journeys():
    """Recognize only the exact captures made before numeric records."""
    from journey_integrity import digest

    root = Path(__file__).resolve().parents[2]
    saved = json.loads(Path(__file__).with_name("journey_history.json").read_bytes())
    archive = root / "docs/evidence"
    observed = {}
    for path in sorted([*archive.glob("run-*.jsonl"), *archive.glob("exceeded-mac-*.jsonl")]):
        rows = [json.loads(line) for line in path.read_bytes().splitlines()]
        if "binary" in rows[0]:
            continue
        revision = rows[0]["revision"]
        profile = rows[0]["profile"]
        assert profile not in observed.setdefault(revision, {})
        observed[revision][profile] = digest(rows)
    assert saved == observed, "Historical series must include the original failed observations"
    print(sum(len(v) for v in observed.values()), "historical studies identified by content")


def numerical_journeys():
    """In-memory test mutations. These copies are never exported as trial results."""
    from estimate_digest import exported
    from journey_integrity import instruments

    root = Path(__file__).resolve().parents[2]
    archive = root / "docs/evidence/run-mac-6b939a1.jsonl"
    rows = [json.loads(line) for line in archive.read_bytes().splitlines()]
    testdata = root / "testdata/replay-8463f08"
    old = {k: json.loads((testdata / (k + ".json")).read_bytes()) for k in "BC"}
    rejected = 0

    def refuse(damaged, current=False):
        nonlocal rejected
        try:
            validate_journeys(damaged, require_current=current)
        except (AssertionError, KeyError, ValueError, TypeError):
            rejected += 1
            return
        raise AssertionError("Invalid numerical report accepted")

    def copied(seq, source):
        seq[-1] = dict(seq[source], trial=30, warmup=False)

    def changed(seq, name):
        for row in seq:
            if row["workload"].startswith(name):
                row["core"] = "f" * 64

    archive_faults = [
        lambda seq: copied(seq, 5),
        lambda seq: copied(seq, 11),
        lambda seq: changed(seq, "B"),
        lambda seq: changed(seq, "C"),
    ]
    for system in ("mac", "linux"):
        path = archive.with_name("run-" + system + "-6b939a1.jsonl")
        saved = [json.loads(line) for line in path.read_bytes().splitlines()]
        assert validate_journeys(saved)
        refuse(saved, current=True)
        for edit in archive_faults:
            invalid = deepcopy(saved)
            edit(invalid)
            refuse(invalid)
    signature = instruments()
    for row in rows:
        first = row["workload"][0]
        answer = None
        if first in old:
            assert row["core"] == old[first]["hashes"]["core"]
            answer = deepcopy(old[first]["estimates"])
        row.update(
            revision="f" * 40,
            target="darwin-arm64",
            binary="a" * 64,
            instruments=signature,
            answer=answer,
        )
    assert validate_journeys(rows, require_current=True)
    for edit in [
        *archive_faults,
        lambda seq: seq[-1].update(binary="1" * 64),
        lambda seq: seq[0].update(target="linux-arm64"),
        lambda seq: seq[1].update(answer=None),
        lambda seq: seq[0].update(answer={}),
        lambda seq: seq[1]["answer"].update(direction="A minus B"),
        lambda seq: seq[1]["answer"].pop("statistic"),
        lambda seq: seq[1]["answer"]["groups"]["B"].update(n=3),
        lambda seq: seq[1]["answer"].update(extra="unexpected"),
        lambda seq: seq[4]["answer"].update(rank=True),
        lambda seq: seq[4]["answer"]["coefficients"][1].update(unit="m"),
        lambda seq: seq[4]["answer"]["coefficients"][1].update(logP=None),
        lambda seq: seq[-1].pop("instruments"),
        lambda seq: [row.update(instruments="d" * 64) for row in seq],
        lambda seq: [row.update(binary="z" * 64) for row in seq],
        lambda seq: seq[1]["answer"].update(p=0.0800068589583931),
        lambda seq: seq[1]["answer"]["interval"].reverse(),
    ]:
        damaged = deepcopy(rows)
        edit(damaged)
        refuse(damaged, True)
    # Even an internally consistent set of revised hashes is insufficient
    # when its numbers disagree with the independent Welch or factorial check.
    for name, edit in [
        ("B", lambda answer: answer.update(p=0.08)),
        ("B", lambda answer: answer.update(df=6)),
        ("C", lambda answer: answer.update(sse=120001)),
        ("C", lambda answer: answer.update(orthogonality=-1e-30)),
        ("C", lambda answer: answer.update(qrDifference=1.1e-12)),
        ("C", lambda answer: answer["coefficients"][1].update(estimate=2.01)),
        ("C", lambda answer: answer["coefficients"][2].update(logP=-138157.67)),
    ]:
        damaged = deepcopy(rows)
        for row in damaged:
            if row["workload"].startswith(name):
                edit(row["answer"])
                row["core"] = exported(name, row["answer"])
        refuse(damaged)
    print(rejected, "historical, repeated, misbound or numerically inconsistent sets refused")


def run():
    journey_guards()
    high_water_limits()
    historical_journeys()
    numerical_journeys()
    cold_guards()
    charges()
    measured_limits()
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
    edge[0]["peak"].update(workerHighWater=512 * MIB, cgroupPeak=1024 * MIB, scratch=512 * MIB)
    assert not summarize("B", edge)["exceeded"]
    # B has a tighter bound than the heavy worker reservation.
    edge[0]["peak"]["workerHighWater"] = 704 * MIB
    reserved = summarize("B", edge)
    assert reserved["admission"]["workerFraction"]["maximum"] == 1
    assert reserved["exceeded"] == ["rss"]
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
