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
from shape_limits import balance, grid, interior, offsets, others, powers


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


def balanced(c):
    bad = []
    total = 0
    for k in balance:
        first = str(2.0 ** (1 - k))
        for sign, op in [(1, "survival"), (-1, "cdf")]:
            xs = [2.0 ** (sign * (k + j)) for j in offsets]
            v = probabilities(c, xs)
            for b in (1, 2):
                target = interior(k, b)
                params = dict(df1=first, df2=2 * b) if sign > 0 else dict(df1=2 * b, df2=first)
                total += len(xs)
                try:
                    output = c.fit(v, spec("f", params, op))["result"]["diagnostics"]
                except AssertionError:
                    bad.extend((op, k, b, x) for x in xs)
                    continue
                for row, t in zip(output, target, strict=True):
                    if not matches(row, t):
                        bad.append((op, k, b, row["input"], row["value"], t))
    print(total, "balanced arguments,", len(bad), "missing or inaccurate", bad[:2], flush=True)
    assert total == 84 and not bad


def cutoffs(c):
    data = json.loads((here / "shape_inverses.json").read_text())
    total = missing = failed = 0
    for key, points in data.items():
        if key.startswith("F"):
            k, b = key[1:].split("_")
            family, params = "f", dict(df1=str(2.0 ** (1 - int(k))), df2=2 * float(b))
        else:
            family, params = "chisq", dict(df=str(2.0 ** (1 - int(key[3:]))))
        total += len(points)
        v = probabilities(c, [p for p, _ in points])
        try:
            output = c.fit(v, spec(family, params, "quantile"))["result"]["diagnostics"]
        except AssertionError as exc:
            missing += len(points)
            print(key, "unavailable", len(points), str(exc)[:88], flush=True)
            continue
        wrong = []
        for row, (p, target) in zip(output, points, strict=True):
            assert float(row["input"]) == p
            v = row["value"]
            if not v or abs(v / target - 1) >= 1e-10:
                wrong.append((p, v, target))
        failed += len(wrong)
        print(key, "wrong cutoffs", len(wrong), wrong[:1], flush=True)
    print(total, "cutoffs,", missing, "unavailable and", failed, "disagreements", flush=True)
    assert total == 60 and not (missing or failed)


if __name__ == "__main__":
    with lab() as client:
        balanced(client)
        cutoffs(client)
        run(client)
