"""Confront both sides of F reciprocity and chi-square against decimal integrals."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import sys

from client import lab
from domain import here
from quantiles import probabilities
from scaled_inputs import spec

sys.path.insert(0, str(here))
from shape_limits import grid, others, powers


def matches(row, target):
    value = row["value"]
    return (
        value is not None
        and 0 < value <= 1
        and abs(value - target) <= 1e-12 + 1e-10 * target
        and abs(value / target - 1) < 1e-10
        and (target >= 1e-8 or abs(row.get("logValue", math.inf) - math.log(target)) < 1e-6)
    )


def run(c):
    ref = json.loads((here / "shape_limits.json").read_text())
    total = missing = failed = 0

    def check(v, xs, family, params, op, key):
        nonlocal total, missing, failed
        total += len(ref[key])
        try:
            output = c.fit(v, spec(family, params, op))["result"]["diagnostics"]
        except AssertionError as exc:
            missing += len(xs)
            print(key, op, "refused", len(xs), str(exc)[:80], flush=True)
            return
        bad = []
        for row, x, target in zip(output, xs, ref[key], strict=True):
            assert float(row["input"]) == x
            if not matches(row, target):
                bad.append((x, row["value"], row.get("logValue"), target))
        failed += len(bad)
        print(key, op, len(bad), "misses", bad[:1], flush=True)

    small = [2.0**e for e in grid if e <= 1]
    chi = probabilities(c, small)
    for k in powers:
        df = str(2.0 ** (1 - k))
        x = [2.0**e for e in grid + (k - 3,)]
        y = [1 / t for t in x]
        numerator, denominator = probabilities(c, x), probabilities(c, y)
        for b in others:
            key = f"F{k}_{b}"
            check(numerator, x, "f", dict(df1=df, df2=2 * b), "survival", key)
            check(denominator, y, "f", dict(df1=2 * b, df2=df), "cdf", key)
        check(chi, small, "chisq", dict(df=df), "survival", f"Chi{k}")
    print(total, "probabilities,", missing, "unavailable and", failed, "disagreements", flush=True)
    assert total == 615 and not (missing or failed)


if __name__ == "__main__":
    with lab() as client:
        run(client)
