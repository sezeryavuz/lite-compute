"""Exercise price arithmetic, the unit boundary and refusal of incomplete data."""

# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import sys
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
import local_usage


def trial(payload, target=None):
    p = subprocess.run(
        [sys.executable, "-I", "-S", "examples/usage.py", "--stdin"],
        input=payload,
        text=True,
        capture_output=True,
    )
    if target is None:
        assert p.returncode and not p.stdout
    else:
        assert not p.returncode
        assert json.loads(p.stdout.partition(" ")[2])["grossUSD"] == target


base = '{"cpu":0,"ram":0,"disk":0,"backups":0,"outbound":0}'
trial(base, "0.00")
for key, price in dict(ram="10.00", cpu="20.00", disk="0.15", backups="0.15", outbound="0.05").items():
    trial(base.replace(f'"{key}":0', f'"{key}":1'), price)
for n in ("true", "-0.01", '"1"', "NaN", "Infinity", "1e-99999999", "null", "[]"):
    trial(base.replace(":0", ":" + n, 1))
trial("{}")
trial(base[:-1] + ',"ram":2}')
trial(base + " " * 1025)
subprocess.run([sys.executable, "-I", "-S", "examples/usage.py"], check=True)

# Cross-check the published measurements independently of the service sampler.
command = [sys.executable, "-B", "tests/performance/local_usage.py"]
facts = json.loads(subprocess.check_output(command))
published = subprocess.check_output([*command, "--table"], text=True)
assert Path("docs/operations/hosting.md").read_text().count(published) == 1
assert facts["revision"] == "06b88314580e01d53b50bef65be5450a18350af2"
assert facts["idle"]["rss"] == 28147712 and facts["idle"]["cgroup"] == 19378176
windows = facts["windows"]
names = ("A", "B", "legacy", "near-limit", "C", "C64")
assert set(windows) == set(names) | {"Service recovery", "Browser recovery"}
journeys = Path("docs/evidence/run-linux-06b8831.jsonl")
timed = [json.loads(line)["peak"] for line in journeys.read_bytes().splitlines()[len(names) :]]
assert len(timed) == 180


def check_window(rows, result):
    ns = sum(r["elapsedNs"] for r in rows)
    cpu = sum(r["cpuUs"] - r["cpuStartUs"] for r in rows)
    assert result["elapsedNs"] == ns and result["lifetimes"] == len(rows)
    assert result["cpuSeconds"] == float(Fraction(cpu, 10**6))
    assert result["meanCPU"] == float(round(Fraction(cpu * 1000, ns), 8))
    for key in ("meanMemory", "meanTrackedBytes"):
        assert result[key] == round(sum(Fraction(r["elapsedNs"], ns) * r[key] for r in rows))
    first = sum(row["cpuStartUs"] for row in rows)
    assert result["cpuBeforeSampling"] == float(Fraction(first, 10**6))
    assert result["samples"] == sum(r["samples"] for r in rows)
    assert result["maxGapNs"] == max(r["maxGapNs"] for r in rows)
    peaks = (
        "cgroupPeak",
        "memory",
        "rss",
        "worker",
        "workerHighWater",
        "processes",
        "catalog.sqlite",
        "catalog.sqlite-journal",
        "objects",
        "scratch",
        "staging",
        "trackedPeak",
    )
    assert result["peaks"] == {k: max(r[k] for r in rows) for k in peaks}


for i, name in enumerate(names):
    check_window(timed[i :: len(names)], windows[name])
check_window(timed, facts["timedStudies"])
for label, stem in (("Service recovery", "hosted"), ("Browser recovery", "browser")):
    path = journeys.with_name(stem + "-current-" + facts["revision"][:7] + ".jsonl")
    events = [json.loads(line) for line in path.read_bytes().splitlines()]
    check_window([r["resources"] for r in events if "resources" in r], windows[label])

service = windows["Service recovery"]
assert service["lifetimes"] == 4 and service["fullBackupBytes"] == 140398726
web = windows["Browser recovery"]
assert web["lifetimes"] == 3 and web["fullBackupBytes"] == 22077474
assert web["requestBodyBytes"] == 1648261 + 21602962
assert web["responseBodyBytes"] == 22728227 + 1312212
assert web["browserPeakRSS"] == 1081745408 and web["peaks"]["cgroupPeak"] == 178659328
# The earlier capture only had a final reading. Never synthesize a mean.
old_trace = Path("docs/evidence/cold-6b939a1.jsonl")
_, legacy = local_usage.idle_window([json.loads(line) for line in old_trace.read_bytes().splitlines()])
assert legacy["rss"] == 27713536 and legacy["cgroup"] == 19058688
assert "meanRSS" not in legacy and "meanMemory" not in legacy


def check_idle(trace):
    records = [json.loads(line) for line in trace.read_bytes().splitlines()]
    samples = records[-3]["idle"]["readings"]
    _, idle = local_usage.idle_window(records)
    assert len(samples) == idle["samples"] == 301
    for name, column in (("meanRSS", 2), ("meanMemory", 3)):
        weighted = sum(
            Fraction(samples[i + 1][0] - samples[i][0], samples[-1][0]) * row[column]
            for i, row in enumerate(samples[:-1])
        )
        assert round(weighted) == idle[name]
        final = deepcopy(records)
        final[-3]["idle"]["readings"][-1][column] -= 1
        assert local_usage.idle_window(final)[1][name] == idle[name]
    return idle


check_idle(Path("docs/evidence/cold-d0c93c5.jsonl"))
assert check_idle(Path("docs/evidence/cold-06b8831.jsonl")) == facts["idle"]


def check_answers():
    original = [local_usage.read(name) for name in ("run-linux", "hosted-current", "browser-current")]
    local_usage.matching_answers(*original)
    changes = [
        lambda j, s, w: j[12].update(core="0" * 64),
        lambda j, s, w: s[1]["studies"]["C"].update(core="0" * 64),
        lambda j, s, w: w[0]["browser"]["runs"].reverse(),
        lambda j, s, w: w[5]["replay"]["runs"][1].update(state="different"),
        lambda j, s, w: w[5]["replay"]["runs"].pop(),
        lambda j, s, w: w[0]["browser"]["errors"].append(1),
        lambda j, s, w: s.append(s[1]),
        lambda j, s, w: w.append(w[0]),
    ]
    for mutate in changes:
        group = deepcopy(original)
        mutate(*group)
        try:
            local_usage.matching_answers(*group)
        except (AssertionError, ValueError):
            continue
        raise AssertionError("Inconsistent studies counted in the usage report")
    print(len(changes), "inconsistent study and recovery records rejected")


check_answers()
print("180 timed studies, seven recovery lifetimes, idle samples and measured body counts checked")
