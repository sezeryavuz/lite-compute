# SPDX-License-Identifier: Apache-2.0
"""Reproduce unresolved differences outside the application. No gate changes."""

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
        if abs(x - y) > 1e-12 + 1e-10 * abs(y):
            failed += 1
            print(method, i, "observed", float(x), "R", y)
if failed:
    raise SystemExit("Unresolved numerical discrepancy. Keep post-hoc methods disabled.")
