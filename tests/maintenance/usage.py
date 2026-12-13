"""Exercise price arithmetic, the unit boundary and refusal of incomplete data."""

# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import sys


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
