"""Closed-form expectations for every row of the balanced calibration design."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
from statistics import NormalDist


def same(actual, expected):
    assert math.isfinite(actual) and abs(actual - expected) <= 1e-12 + 1e-10 * abs(expected), (
        actual,
        expected,
    )


def check(estimates, diagnostics):
    n = 120000
    normal = NormalDist()
    same(estimates["orthogonality"], 0)
    same(estimates["qrDifference"], 0)
    assert estimates["rank"] == 3 and estimates["influences"] == 0
    for i, line in zip(range(n), diagnostics.splitlines(), strict=True):
        row = json.loads(line)
        sign = 1 if i % 2 else -1
        x = 1 if i % 8 >= 4 else -1
        z = 1 if i % 4 >= 2 else -1
        assert row["record"] == i + 1 and row["influential"] is False
        same(row["fitted"], 10 + 2 * x - 3 * z)
        same(row["residual"], sign)
        same(row["leverage"], 3 / n)
        same(row["cook"], 1 / (n - 3))
        # Lower half in input order followed by upper half in input order.
        rank = i // 2 + (n // 2 if sign > 0 else 0)
        same(row["normalQuantile"], normal.inv_cdf((rank + 0.5) / n))
