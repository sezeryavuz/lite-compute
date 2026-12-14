"""Render two reproducible Markdown tables from a launch trace and six studies."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from report import cold, summarize, validate_journeys


def mib(value):
    return "<0.01" if 0 < value < 0.005 * 2**20 else f"{value / 2**20:.2f}"


def pair(data):
    return f"{data['median']:.3f} / {data['p95']:.3f}"


def render(starts, trials):
    boot = cold(starts)
    assert boot["trials"] == 20 and not boot["exceeded"]
    names = validate_journeys(trials)
    for record in trials:
        for key in ("revision", "binary", "profile"):
            assert record[key] == boot[key]
        assert record["target"] == boot["platform"]
    small = boot["profile"] == "small"
    kinds = "Cgroup | Worker peak" if small else "Single process | Worker sample"
    time = [
        "| Study | Warm-up answer | Freeze | Fit | Answer | Replay | Export + replay | CPU s |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    space = [
        f"| Study | Tree RSS | {kinds} | Worker share | Saved | Scratch | Library |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in names:
        rows = [r for r in trials if r["workload"] == name]
        report = summarize(name, rows)
        assert report["trials"] == 30 and report["errors"] == 0 and not report["exceeded"]
        times = [pair(report["seconds"][k]) for k in ("freeze", "fit", "answer", "replay", "roundTrip")]
        warm = rows[0]["seconds"]["answer"]
        time.append(f"| {name} | {warm:.3f} | " + " | ".join(times) + f" | {report['cpuSeconds']:.2f} |")
        peak = report["peakBytes"]
        boundary = peak["cgroupPeak"] if small else peak["processHighWater"]
        worker = peak["workerHighWater"] if small else peak["worker"]
        fraction = report["admission"]["workerFraction"]["maximum"]
        library = max(r["peak"]["trackedPeak" if small else "total"] for r in rows)
        scratch = max(r["peak"]["scratch"] for r in rows)
        assert library >= scratch
        values = [
            name,
            mib(peak["rss"]),
            mib(boundary),
            mib(worker),
            f"{fraction:.2%}",
            mib(peak["steady"]),
            mib(scratch),
            mib(library),
        ]
        space.append("| " + " | ".join(values) + " |")
    return "\n".join([*time, "", *space])


def read(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("launches", type=Path)
    cli.add_argument("studies", type=Path)
    args = cli.parse_args()
    print(render(read(args.launches), read(args.studies)))
