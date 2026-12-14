"""Check log probabilities when very few binary64 increments separate p from zero."""

# SPDX-License-Identifier: Apache-2.0
import math

from client import lab
from comparisons import rows
from domain import close, col, fit, independent, references, source

LOG_ERROR = 1e-6
ID = col("id", "id")
Y = col("y", "int64", unit="1")


def run(c):
    failures = []
    seen = set()

    def check(method, key, result):
        t, df, expected = references["edge" + key]
        assert (method, key) not in seen
        seen.add((method, key))
        close(result["statistic"], t)
        if "df2" in result:
            assert result["df1"] == 2
            close(result["df2"], df)
        if "df" in result:
            close(result["df"], df)
        logp, p = result.get("logP"), result["p"]
        if (
            p == 0
            or logp is None
            or not math.isfinite(logp)
            or abs(logp - expected) > LOG_ERROR
            or (p is not None and (not 0 < p <= 1 or abs(math.log(p) - expected) > LOG_ERROR))
            or (p is None and result.get("tail") != "Below normal binary64 range")
        ):
            failures.append((method, key, p, logp, expected))
        else:
            print(method, "log p agrees with R", flush=True)

    common = dict(response="y", design=independent)
    groups = dict(common, group="g")
    both = dict(groups, contrast=["A", "B"])
    # Variation in the paired difference is exactly the one-sample series.
    first = [1789] + [789, 2789] * 512
    v = source(c, enumerate(first), [ID, Y])
    check("one", "Mean", fit(c, v, "one", null="0", nullUnit="1", **common))
    v = source(
        c,
        [(i, "A", i + y) for i, y in enumerate(first)]
        + [(i, "B", i) for i in reversed(range(len(first)))],
        [ID, col("g", "text"), Y],
    )
    paired = dict(both, design=dict(independent, kind="paired", visit="g"))
    check("paired", "Mean", fit(c, v, "paired", **paired))

    def two(n, delta):
        return rows(
            c, [("A", delta + x) for x in [-1000, 1000] * n] + [("B", x) for x in [-1000, 1000] * n]
        )

    v = two(256, 3585)
    for kind in ("welch", "student"):
        check(kind, "Two", fit(c, v, kind, commonVariance=kind == "student", **both))
    check("yuen", "Trim", fit(c, two(425, 4646), "yuen", **both))

    # Keep representable unit differences while changing degrees of freedom.
    small = [334 * 10**12 + e for e in [0] + [-1, 1] * 11]
    v = source(c, enumerate(small), [ID, Y])
    check("one", "SmallMean", fit(c, v, "one", null="0", nullUnit="1", **common))
    v = source(
        c,
        [(i, "A", i + y) for i, y in enumerate(small)]
        + [(i, "B", i) for i in reversed(range(len(small)))],
        [ID, col("g", "text"), Y],
    )
    check("paired", "SmallMean", fit(c, v, "paired", **paired))
    for arm, delta, methods in [(6, 683, ("welch", "student")), (9, 837, ("yuen",))]:
        v = rows(
            c, [("A", delta * 10**12 + x) for x in [-1, 1] * arm] + [("B", x) for x in [-1, 1] * arm]
        )
        for k in methods:
            args = dict(both, commonVariance=k == "student") if k != "yuen" else both
            check(k, "SmallTrim" if k == "yuen" else "SmallTwo", fit(c, v, k, **args))

    for kind, slope in [("linear", 1793), ("hc3", 1200)]:
        records = [
            (i, x, slope * x + e)
            for i, (x, e) in enumerate([(x, e) for x in [-1, 1] for e in [-1000, 1000]] * 256)
        ]
        v = source(c, records, [ID, col("x", "int64", unit="1"), Y])
        res = fit(c, v, kind, predictors=["x"], **common)
        check(kind, "Slope" if kind == "linear" else "HC3", res["coefficients"][1])
        if kind == "linear":
            corr = fit(
                c,
                v,
                "pearson",
                columns=["x", "y"],
                design=dict(independent, bivariateNormal=True),
                inference=True,
            )
            check("pearson", "Correlation", corr["pairs"][0])

    for kind, shift in [("anova", 1560), ("welch_anova", 1802)]:
        v = rows(c, [(str(g), g * shift + e) for g in [-1, 0, 1] for e in [-1000, 1000] * 256])
        equal = kind == "anova"
        check(kind, "F" if equal else "WelchF", fit(c, v, kind, commonVariance=equal, **groups))
    v = rows(c, [("A", 1), ("B", 0)] * 736)
    check("chi_square", "Table", fit(c, v, "chi_square", **groups))
    v = rows(c, [("A", 1), ("B", 2), ("C", 3)] * 493)
    check("kruskal", "K", fit(c, v, "kruskal", **groups))
    assert len(seen) == 17 and not failures, failures
    print("Seventeen log probabilities agree at the binary64 boundary")


if __name__ == "__main__":
    with lab() as c:
        run(c)
