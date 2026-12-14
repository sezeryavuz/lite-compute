"""Audit the service, client, saved answer and timing of each fresh browser trial."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import re
import subprocess
from copy import deepcopy
from pathlib import Path

from report import MIB, aggregate, number, root, size

# Regression identities. The measurement also compares unrounded numbers
# with analytic or independent statistical references before emitting a row.
answers = {
    "A": json.loads((root / "vectors.json").read_bytes())["core"][0],
    "B": json.loads((root / "replay-8463f08/B.json").read_bytes())["hashes"]["core"],
}
keys = set(
    "answerNs binary browser clientRSS clientSamples core cpuSeconds empty free instruments peak phasesNs processHighWater revision saved trial workload".split()
)
levels = set("rss scratch spill staging total worker".split())
phases = ("Service", "Browser", "Pair", "Prepare", "Fit")
limits = {"A": (60, 128), "B": (120, 512)}


def read(path):
    return [json.loads(b) for b in path.read_bytes().splitlines()]


def check(rows):
    assert len(rows) == 62
    for pos, row in enumerate(rows):
        assert type(row) is dict and row.keys() == keys
        name = "AB"[pos % 2]
        assert row["workload"] == name and size(row["trial"], 0) == pos // 2
        assert row["core"] == answers[name]
        assert re.fullmatch("[0-9a-f]{40}", row["revision"])
        for key in ("binary", "instruments"):
            assert re.fullmatch("[0-9a-f]{64}", row[key])
        assert re.fullmatch(r"[0-9]+(\.[0-9]+){3}", row["browser"])
        for key in ("revision", "binary", "browser", "instruments"):
            assert row[key] == rows[0][key]
        for key in ("clientRSS", "clientSamples", "empty", "free", "saved", "processHighWater"):
            size(row[key])
        assert row["empty"] <= 10 * MIB and number(row["cpuSeconds"]) > 0
        values = row["phasesNs"]
        assert type(values) is list and len(values) == len(phases)
        assert sum(size(v) for v in values) == size(row["answerNs"])
        peak = row["peak"]
        assert type(peak) is dict and peak.keys() == levels
        for key in levels:
            size(peak[key], 0)
        assert peak["total"] >= peak["scratch"] >= peak["spill"]
        assert peak["rss"] >= peak["worker"] and peak["rss"] > 0
    assert len({tuple(r["phasesNs"]) for r in rows}) == len(rows)
    out = {}
    for i, name in enumerate("AB"):
        first, *timed = rows[i::2]
        series = [first, *timed]
        seconds, ceiling = limits[name]
        results = aggregate(r["answerNs"] / 1e9 for r in timed)
        durations = {
            label: aggregate(r["phasesNs"][j] / 1e9 for r in timed) for j, label in enumerate(phases)
        }
        peaks = {k: max(r["peak"][k] for r in series) for k in sorted(levels)}
        for key in ("processHighWater", "saved", "clientRSS", "empty"):
            peaks[key] = max(r[key] for r in series)
        assert max(peaks["rss"], peaks["processHighWater"]) <= ceiling * MIB
        # Check the nearest-rank observation in nanoseconds, before display rounding.
        assert sorted(r["answerNs"] for r in timed)[28] <= seconds * 10**9
        out[name] = dict(
            warmup=first["answerNs"] / 1e9,
            answer=results,
            phases=durations,
            peak=peaks,
            cpu=sum(r["cpuSeconds"] for r in timed),
            free=min(r["free"] for r in series),
        )
    return out


def table(summary):
    def pair(stats):
        return f"{stats['median']:.3f} / {stats['p95']:.3f}"

    lines = [
        "| Study | Warm-up | " + " | ".join(phases) + " | First answer | CPU s |",
        "| --- |" + " ---: |" * 8,
    ]
    for name, item in summary.items():
        durations = [pair(item["phases"][p]) for p in phases]
        cells = [name, f"{item['warmup']:.3f}", *durations, pair(item["answer"]), f"{item['cpu']:.3f}"]
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend(
        [
            "",
            "| Study | Service tree | Individual process | Worker | Browser and driver | Library | Scratch | Saved |",
            "| --- |" + " ---: |" * 7,
        ]
    )
    for name, item in summary.items():
        mem = ["rss", "processHighWater", "worker", "clientRSS", "total", "scratch", "saved"]
        cells = [name, *[f"{item['peak'][k] / MIB:.3f}" for k in mem]]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def confirm(rows, source):
    # Recreate the sampling code identity independently of the runner.
    assert re.fullmatch("[a-f0-9]{40}", source)
    digest = hashlib.sha256()
    for filename in (
        "performance/first_browser.py",
        "performance/sample.py",
        "performance/spill.py",
        "contract/client.py",
        "contract/domain.py",
        "contract/motion.py",
        "contract/formats.py",
    ):
        data = subprocess.check_output(["git", "cat-file", "blob", source + ":tests/" + filename])
        digest.update(hashlib.sha256(data).digest())
    assert digest.hexdigest() == rows[0]["instruments"]
    for path in ("tests/science/reference.tsv", "testdata/vectors.json"):
        original = subprocess.check_output(["git", "cat-file", "blob", source + ":" + path])
        assert original == (root.parent / path).read_bytes()


def refuse(rows):
    changes = [
        lambda r: r.pop(),
        lambda r: r.reverse(),
        lambda r: r[1].update(trial=False),
        lambda r: r[-1].update(core=r[0]["core"]),
        lambda r: r[0].update(browser="local"),
        lambda r: r[4].update(clientSamples=0),
        lambda r: r[8].update(cpuSeconds=float("nan")),
        lambda r: r[9].update(instruments="f" * 64),
        lambda r: r[-2].update(binary="0" * 64),
        lambda r: r[55].update(revision="1" * 40),
        lambda r: r[13].update(extra=True),
        lambda r: r[24]["phasesNs"].pop(),
        lambda r: r[38].update(answerNs=r[38]["answerNs"] + 1),
        lambda r: r[5].update(answerNs=r[4]["answerNs"], phasesNs=r[4]["phasesNs"]),
        lambda r: r[0].update(processHighWater=128 * MIB + 1),
        lambda r: r[-1]["peak"].update(rss=512 * MIB + 1),
        lambda r: r[-3]["peak"].update(worker=512 * MIB + 1),
    ]
    for alter in changes:
        damaged = deepcopy(rows)
        alter(damaged)
        try:
            check(damaged)
        except AssertionError:
            continue
        raise AssertionError("Accepted inconsistent timing evidence")
    for i, case in enumerate("AB"):
        ns = limits[case][0] * 10**9
        altered = deepcopy(rows)
        for pos in (2 + i, 4 + i):
            row = altered[pos]
            row["answerNs"] = ns + 1
            row["phasesNs"][-1] = ns + 1 - sum(row["phasesNs"][:-1])
        try:
            check(altered)
        except AssertionError:
            continue
        raise AssertionError("Accepted p95 above the deadline")
    return len(changes) + 2


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("records", type=Path)
    cli.add_argument("--table", action="store_true")
    args = cli.parse_args()
    result = check(read(args.records))
    print(table(result) if args.table else json.dumps(result, sort_keys=True))
