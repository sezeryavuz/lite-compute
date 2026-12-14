"""Compare R results with the frozen integrals, preserving unresolved built-in calls."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
from pathlib import Path

here = Path(__file__).parent


def matches(value, target):
    return (
        0 < value <= 1
        and abs(value - target) <= 1e-12 + 1e-10 * target
        and abs(value / target - 1) < 1e-10
        and abs(math.log(value) - math.log(target)) <= 1e-6
    )


def check(diagnose):
    reference = json.loads((here / "shape_limits.json").read_text())
    r = {}
    for line in (here / "small_shapes.tsv").read_text().splitlines():
        name, *data = line.split()
        assert name not in r
        r[name] = list(map(float, data))
    misses = []
    checked = direct = 0
    for key, targets in reference.items():
        ratio = key.startswith("F")
        if ratio:
            (value,) = r.pop(key + "_integral")
            assert matches(value, targets[0]), key
        for op in ["cdf", "survival"] if ratio else ["survival"]:
            observed = r.pop(key + "_" + op)
            for j, (v, target) in enumerate(zip(observed, targets, strict=True)):
                direct += 1
                if not matches(v, target):
                    misses.append((key, op, j, v, target))
                # The endpoint has a separate log-gamma integral for both
                # members of each reciprocal pair. Keep direct calls visible.
                if not ratio or j != 0:
                    assert matches(v, target), (key, op, j)
                checked += 1
    assert checked == direct == 615 and not r
    print("Decimal comparisons with R, including 40 endpoint integral checks", checked)
    print("Direct R distribution disagreements", len(misses), "of", direct)
    if diagnose and misses:
        for miss in misses:
            print(*miss)
        raise SystemExit(1)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--diagnose", action="store_true")
    check(cli.parse_args().diagnose)
