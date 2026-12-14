"""Analytic matrix and interval targets for a corrected measurement."""

# SPDX-License-Identifier: Apache-2.0
import math
from itertools import combinations

from domain import close, col, independent, method_id, references
from summary_examples import pair

title = "Last of sixteen measurements"
line = "Four independent units"
endpoint = "Nearly exact ordering"
variables = [f"m{i:02d}" for i in range(16)]
units = ["m"] * 14 + ["s", "°C"]
keys = list(combinations(range(16), 2))
methods = ["covariance", "pearson", "spearman"]
# For x = 1, 2, 3, 4 and y = 1, 2, 3, 3 the centred sums of
# squares are 5 and 11/4. The centred product sum is 7/2.
# Average ranks replace y by 1, 2, 3.5, 3.5 and give both
# a centred product sum and a y sum of squares of 9/2.
r = 7 / math.sqrt(55)
rho = math.sqrt(9 / 10)
# At n=4 the Fisher standard error is 1. Under the zero-correlation
# bivariate normal null the distribution of r is uniform on [-1,1].
limits = [math.tanh(math.atanh(r) + sign * 1.959963984540054) for sign in (-1, 1)]
p = 1 - r


def expected(kind, i, j, corrected):
    changed = corrected and j == 15
    sign = -1 if (i + j) % 2 else 1
    # All even channels increase, all odd channels before the last decrease.
    if j == 15:
        sign = -sign
    if kind == "covariance":
        return sign * (7 / 6 if changed else 5 / 3)
    return sign * ((r if kind == "pearson" else rho) if changed else 1)


def product(i, j):
    if j == 15:
        return ("s" if i == 14 else "m") + "*deltaC"
    return "m*s" if j == 14 else "m^2"


def matrix(c):
    fields = [col(name, "int64", unit=unit) for name, unit in zip(variables, units, strict=True)]
    rows = [[a if i % 2 == 0 else 5 - a for i in range(15)] + [a] for a in range(1, 5)]
    versions = pair(c, title, fields, rows, rows[:3] + [rows[-1][:-1] + [3]])
    saved = {}
    for method in methods:
        request = dict(method=method_id(method), columns=variables, floatReview=True)
        fits = [c.fit(v, request) for v in versions]
        for changed, run in enumerate(fits):
            assert run["result"]["counts"] == dict(total=4, selected=4, used=4)
            e = run["result"]["estimates"]
            assert e["mask"] == "common complete cases"
            assert e["axisUnits"] == dict(zip(variables, units, strict=True))
            for (i, j), value in zip(keys, e["pairs"], strict=True):
                assert [value["left"], value["right"]] == [variables[i], variables[j]]
                assert value["n"] == 4 and "p" not in value
                close(value["estimate"], expected(method, i, j, changed))
                if method == "covariance":
                    assert value["unit"] == product(i, j) and value["divisor"] == 3
                else:
                    assert value["unit"] == "1"
                if method == "spearman":
                    last = int(changed and j == 15)
                    assert value["ties"] == [0, last] and value["differentRanks"] == 2 * last
                    assert value["orderComparison"] == (
                        "same" if expected(method, i, j, changed) > 0 else "reversed"
                    )
        saved[method] = fits
    return saved


def test_request():
    return dict(
        method=method_id("pearson"),
        columns=["x", "y"],
        floatReview=True,
        design=dict(independent, bivariateNormal=True),
        inference=True,
    )


def inference(c):
    fields = [col("id", "id"), col("x", "int64", unit="m"), col("y", "int64", unit="s")]
    before = [(i, i, i) for i in range(1, 5)]
    versions = pair(c, line, fields, before, before[:3] + [(4, 4, 3)])
    fit = test_request()
    saved = [c.fit(v, fit) for v in versions]
    omitted = c.fit(
        versions[1], dict(fit, where=[dict(column="x", op="lt", value="4", unit="m")], exploratory=True)
    )
    assert omitted["result"]["counts"] == dict(total=4, selected=3, used=3)
    for run in (saved[0], omitted):
        item = run["result"]["estimates"]["pairs"][0]
        assert item["estimate"] == 1 and item["interval"] is None and item["reason"] and "p" not in item
    test = saved[1]["result"]["estimates"]["pairs"][0]
    assert test["df"] == 2
    close([test["estimate"], test["p"], *test["interval"]], [r, p, *limits])
    reversed_axes = c.fit(versions[1], dict(fit, columns=["y", "x"]))
    return saved, omitted, reversed_axes


def rounded(c):
    # Compare the exact line against the orthogonal perturbation at
    # 2^-600. Both estimates and both interval endpoints can round
    # to one. The nonzero tail still has a finite natural logarithm.
    fields = [col("id", "id"), col("x", "int64", unit="1"), col("y", "float64", unit="1")]

    def sample(e):
        return [(0, -1, -1), (1, 0, e), (2, 1, 1), (3, 0, -e)]

    versions = pair(c, endpoint, fields, sample(0), sample(2.0**-600))
    runs = [c.fit(v, test_request()) for v in versions]
    a, b = [run["result"]["estimates"]["pairs"][0] for run in runs]
    assert a["estimate"] == b["estimate"] == 1 and "roundedToBoundary" not in a
    assert b["roundedToBoundary"] and b["interval"] == [1, 1] and b["p"] is None
    logp = references["rightAngle2"][references["rightAnglePowers"].index(600)]
    close(b["logP"], logp, 1e-6)
    return runs
