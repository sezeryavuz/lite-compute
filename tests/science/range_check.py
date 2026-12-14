"""Diagnose held post-hoc procedures without changing the R gate or enabling them."""

# SPDX-License-Identifier: Apache-2.0
import json
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path

from scipy.stats import tukey_hsd

here = Path(__file__).parent
r = {
    key: list(map(D, rest))
    for key, *rest in (row.split() for row in (here / "reference.tsv").read_text().splitlines())
}
balanced = ([1, 2, 3, 4, 5, 6], [4, 5, 6, 7, 8, 9], [10, 11, 12, 13, 14, 16])
unequal = ([2, 3, 3, 4, 5, 7], [4, 5, 7, 8, 9, 10, 11, 14], [-2, 0, 1, 2, 3, 4, 5, 6, 7, 8, 10])


def agrees(actual, target):
    return actual.is_finite() and abs(actual - target) <= D("1e-12") + D("1e-10") * abs(target)


def quantities(groups, pooled):
    fit = tukey_hsd(*groups, equal_var=pooled)
    ci = fit.confidence_interval(0.95)
    return {"estimate": fit.statistic, "lower": ci.low, "upper": ci.high, "tail": fit.pvalue}


def compare(groups, path):
    oracle = json.loads((here / path).read_text())
    failed = []
    checked = 0
    for method in ("pooled", "welch"):
        fields = quantities(groups, method == "pooled")
        for part, (field, arr) in enumerate(fields.items()):
            for index, (i, j) in enumerate(combinations(range(3), 2)):
                pair = method + str(j + 1) + "-" + str(i + 1)
                actual = D.from_float(float(arr[j, i]))
                target = D(oracle[pair][field])
                if not agrees(actual, target):
                    raise AssertionError((pair, field, actual, target))
                # Reversing a contrast swaps and negates its endpoints
                # and preserves the family-adjusted two-sided probability.
                mirror = {"lower": "upper", "upper": "lower"}.get(field, field)
                reverse = D.from_float(float(fields[mirror][i, j]))
                assert agrees(reverse, target if field == "tail" else -target)
                checked += 1
                reference = None
                if groups == unequal:
                    reference = r["kramer" if method == "pooled" else "gamesUnequal"][part * 3 + index]
                    if method == "welch" and field == "estimate":
                        assert agrees(r["gamesUnequal"][12 + index], D(oracle[pair]["df"]))
                elif method == "pooled":
                    reference = r["tukey"][part * 3 + index]
                elif (i, j, field) == (0, 2, "tail"):
                    reference = r["games"][0]
                if reference is not None and not agrees(reference, target):
                    failed.append((pair, field, str(abs(reference - target))))
    print(path, "SciPy values within the independent polar tolerance:", checked)
    print("Disagreements between R and the polar calculation:", len(failed))
    for item in failed:
        print(*item)


def two_group_check():
    for pooled, name in ((True, "twoCommon"), (False, "twoWelch")):
        fields = quantities(unequal[:2], pooled)
        for (field, arr), ref in zip(fields.items(), r[name][:4], strict=True):
            actual = D.from_float(float(arr[1, 0]))
            assert agrees(actual, ref), (name, field, actual, ref)
    print("Single contrast against pooled and Welch t references passed")


compare(balanced, "range.json")
compare(unequal, "range-unequal.json")
two_group_check()
print("The pre-existing R comparison and holds apply independently.")
