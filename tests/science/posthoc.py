# SPDX-License-Identifier: Apache-2.0
"""Reproduce unresolved differences outside the application. No gate changes."""

import math
from pathlib import Path

import numpy as np
from scipy import stats

refs = {
    s[0]: list(map(float, s[1:]))
    for line in Path(__file__).with_name("reference.tsv").read_text().splitlines()
    if (s := line.split())
}
values = [np.arange(1, 7), np.arange(4, 10), np.array([10, 11, 12, 13, 14, 16])]
failed = 0
for method, common in (("tukey", True), ("games", False)):
    fit = stats.tukey_hsd(*values, equal_var=common)
    if common:
        ci = fit.confidence_interval(0.95)
        actual = [
            arr[j, i]
            for arr in (fit.statistic, ci.low, ci.high, fit.pvalue)
            for i, j in ((0, 1), (0, 2), (1, 2))
        ]
    else:
        actual = [fit.pvalue[2, 0]]
    for i, (x, y) in enumerate(zip(actual, refs[method], strict=True)):
        if not math.isfinite(x) or abs(x - y) > 1e-12 + 1e-10 * abs(y):
            failed += 1
            print(method, i, "observed", float(x), "R", y)
print("Original fixture disagreements:", failed)
previous = failed
unequal = (
    [2, 3, 3, 4, 5, 7],
    [4, 5, 7, 8, 9, 10, 11, 14],
    [-2, 0, 1, 2, 3, 4, 5, 6, 7, 8, 10],
)
for method, common in (("kramer", True), ("gamesUnequal", False)):
    fit = stats.tukey_hsd(*unequal, equal_var=common)
    ci = fit.confidence_interval(0.95)
    # The last three Games–Howell reference fields carry the pairwise
    # degrees of freedom. SciPy does not return those in its public result.
    baseline = refs[method]
    assert len(baseline) == (12 if common else 15)
    for part, arr in enumerate((fit.statistic, ci.low, ci.high, fit.pvalue)):
        for i, (row, column) in enumerate(((1, 0), (2, 0), (2, 1))):
            field = part * 3 + i
            x, y = float(arr[row, column]), baseline[field]
            if not math.isfinite(x) or abs(x - y) > 1e-12 + 1e-10 * abs(y):
                failed += 1
                print(method, field, "observed", x, "R", y)
print("Unequal sample disagreements:", failed - previous)
if failed:
    raise SystemExit("Unresolved numerical discrepancy. Keep post-hoc methods disabled.")
