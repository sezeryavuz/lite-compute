"""Exercise price arithmetic, the unit boundary and refusal of incomplete data."""

# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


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
assert facts["revision"] == "6b939a1c30a74189d03590ba34ca4bcf08934467"
assert facts["idle"]["rss"] == 27713536 and facts["idle"]["cgroup"] == 19058688
windows = facts["windows"]
names = ("A", "B", "legacy", "near-limit", "C", "C64")
assert set(windows) == set(names) | {"Service recovery", "Browser recovery"}
journeys = Path("docs/evidence/run-linux-6b939a1.jsonl")
timed = [json.loads(line)["peak"] for line in journeys.read_bytes().splitlines()[len(names) :]]
assert len(timed) == 180
for i, name in enumerate(names):
    rows = timed[i :: len(names)]
    result = windows[name]
    ns = sum(r["elapsedNs"] for r in rows)
    cpu = sum(r["cpuUs"] - r["cpuStartUs"] for r in rows)
    assert result["elapsedNs"] == ns and result["lifetimes"] == 30
    assert result["cpuSeconds"] == float(Fraction(cpu, 10**6))
    assert result["meanCPU"] == float(round(Fraction(cpu * 1000, ns), 8))
    for key in ("meanMemory", "meanTrackedBytes"):
        assert result[key] == round(sum(Fraction(r["elapsedNs"], ns) * r[key] for r in rows))
    for key in ("cgroupPeak", "workerHighWater", "trackedPeak", "scratch"):
        assert result["peaks"][key] == max(r[key] for r in rows)

service = windows["Service recovery"]
assert service["lifetimes"] == 4 and service["fullBackupBytes"] == 140398726
web = windows["Browser recovery"]
assert web["lifetimes"] == 3 and web["fullBackupBytes"] == 22077474
assert web["requestBodyBytes"] == 1648261 + 21602962
assert web["responseBodyBytes"] == 22448178 + 1048557
assert web["browserPeakRSS"] == 1077547008 and web["peaks"]["cgroupPeak"] == 178216960
print(
    "180 timed studies, seven recovery lifetimes, five-minute idle sample and measured body counts checked"
)
