"""Diagnose held post-hoc procedures without changing the R gate or enabling them."""

# SPDX-License-Identifier: Apache-2.0
import json
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path

from scipy.stats import tukey_hsd

here = Path(__file__).parent
groups = ([1, 2, 3, 4, 5, 6], [4, 5, 6, 7, 8, 9], [10, 11, 12, 13, 14, 16])
oracle = json.loads((here / "range.json").read_text())
r = {
    key: list(map(D, rest))
    for key, *rest in (row.split() for row in (here / "reference.tsv").read_text().splitlines())
}
failed = []
checked = 0
for method in ("pooled", "welch"):
    fit = tukey_hsd(*groups, equal_var=method == "pooled")
    ci = fit.confidence_interval(0.95)
    fields = {"estimate": fit.statistic, "lower": ci.low, "upper": ci.high, "tail": fit.pvalue}
    for part, (field, arr) in enumerate(fields.items()):
        for index, (i, j) in enumerate(combinations(range(3), 2)):
            pair = method + str(j + 1) + "-" + str(i + 1)
            actual = D.from_float(float(arr[j, i]))
            target = D(oracle[pair][field])
            tolerance = D("1e-12") + D("1e-10") * abs(target)
            if not actual.is_finite() or abs(actual - target) > tolerance:
                raise AssertionError((pair, field, actual, target))
            checked += 1
            reference = None
            if method == "pooled":
                reference = r["tukey"][part * 3 + index]
            elif (i, j, field) == (0, 2, "tail"):
                reference = r["games"][0]
            if reference is not None and abs(reference - target) > tolerance:
                failed.append((pair, field, str(abs(reference - target))))
print("SciPy values within the independent polar tolerance:", checked)
print("Disagreements between R and the polar calculation:", len(failed))
for item in failed:
    print(*item)
print("The pre-existing R comparison and holds apply independently.")
