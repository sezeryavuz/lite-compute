"""Summarize one revision's offline Linux observations without inferring a bill."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path

from report import cold, summarize, validate_journeys
from service_meter import combine, period

evidence = Path(__file__).resolve().parents[2] / "docs/evidence"
revision = "6b939a1c30a74189d03590ba34ca4bcf08934467"
digests = {
    "cold": "6f998caab61f8aa37eb7a938ad1d85797f9f5002f30adccc401dd76d0d55e8db",
    "run-linux": "69efc3e28bab403ccecaf14887b3ecf162251993af882bf1979b585ac97c686e",
    "hosted-current": "1fcbb41699f5d9a66c608bbcf4c54f6c5cf9ca9d1570aea358c5752c6d59ae78",
    "browser-current": "1b76e2833a05af98dd650bcbed5b3dc3facbad35a10f613bed4da57b94f9ddcf",
}


def read(prefix):
    raw = (evidence / f"{prefix}-{revision[:7]}.jsonl").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digests[prefix]
    return [json.loads(line) for line in raw.splitlines()]


def idle_window(records):
    # Match the left-endpoint convention of service_meter.summarize.
    # The last sample closes an interval. It has no invented duration.
    launch = cold(records)
    assert not launch["exceeded"]
    idle = launch["idle"].copy()
    if "image" in launch:
        samples = records[-3]["idle"]["readings"]
        duration = samples[-1][0]
        assert duration == round(idle["interval"] * 1e9)
        for field, column in (("meanRSS", 2), ("meanMemory", 3)):
            total = sum(a[column] * (b[0] - a[0]) for a, b in zip(samples[:-1], samples[1:], strict=True))
            idle[field] = round(total / duration)
        assert idle["meanMemory"] <= idle["peakCgroup"]
        assert idle["meanRSS"] <= idle["peakRSS"]
    return launch, idle


def matching_answers(journeys, service, web):
    expected = {r["workload"]: r["core"] for r in journeys if r["trial"] == 0}
    assert all(expected[r["workload"]] == r["core"] for r in journeys)
    (measurements,) = (r["studies"] for r in service if "studies" in r)
    assert set(measurements) == set("ABC")
    assert all(m["core"] == expected[name] for name, m in measurements.items())
    for action in ("browser", "replay"):
        (session,) = (r[action] for r in web if action in r)
        assert session["errors"] == []
        for name, result in zip("ABC", session["runs"], strict=True):
            assert result["core"] == expected[name]
            if action == "replay":
                assert result["state"] == "exact match"


def summary():
    launches, idle = idle_window(read("cold"))
    journeys = read("run-linux")
    service = read("hosted-current")
    web = read("browser-current")
    assert all(r["profile"] == "small" and r["revision"] == revision for r in journeys)
    if "image" in launches:
        assert launches["revision"] == revision and launches["profile"] == "small"
        for observation in journeys:
            assert observation["target"] == launches["platform"]
            assert observation["binary"] == launches["binary"]
    matching_answers(journeys, service, web)
    groups = {}
    for name in validate_journeys(journeys):
        selected = [r for r in journeys if r["workload"] == name]
        assert not summarize(name, selected)["exceeded"]
        groups[name] = combine([r["peak"] for r in selected if not r["warmup"]])
    for name, rows in (("Service recovery", service), ("Browser recovery", web)):
        meter = period(rows)
        (backup,) = (r["backupBytes"] for r in rows if "backupBytes" in r)
        meter["fullBackupBytes"] = backup
        if name == "Browser recovery":
            sessions = [r[key] for r in rows for key in ("browser", "replay") if key in r]
            assert len(sessions) == 2 and all(not s["errors"] for s in sessions)
            # The proxy reports directions from the service's point of view.
            meter["responseBodyBytes"] = sum(s["sentBytes"] for s in sessions)
            meter["requestBodyBytes"] = sum(s["receivedBytes"] for s in sessions)
            meter["browserPeakRSS"] = max(s["browserRSS"] for s in sessions)
        groups[name] = meter
    timed = combine([r["peak"] for r in journeys if not r["warmup"]])
    assert timed["lifetimes"] == 180
    return dict(revision=revision, idle=idle, windows=groups, timedStudies=timed)


def table(groups):
    yield "| Workload | Starts | Seconds | CPU s | vCPU | Mean MB | Peak MB | Mean files MB | Peak files MB | Scratch MB |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    for name, record in groups.items():
        peak = record["peaks"]
        amounts = (
            record["meanMemory"],
            peak["cgroupPeak"],
            record["meanTrackedBytes"],
            peak["trackedPeak"],
            peak["scratch"],
        )
        cells = [
            name,
            str(record["lifetimes"]),
            f"{record['elapsedNs'] / 1e9:.3f}",
            f"{record['cpuSeconds']:.3f}",
            f"{record['meanCPU']:.4f}",
        ]
        cells.extend(f"{n / 1e6:.3f}" for n in amounts)
        yield "| " + " | ".join(cells) + " |"


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--table", action="store_true", help="Print the report table in decimal MB")
    args = cli.parse_args()
    results = summary()
    if args.table:
        print(*table(results["windows"]), sep="\n")
    else:
        print(json.dumps(results, sort_keys=True, indent=2, allow_nan=False))
