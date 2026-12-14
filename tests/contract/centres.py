"""Known mean contrasts, sample covariance and separated means with small within-arm variation."""

# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction

from client import lab
from comparisons import rows
from domain import close, col, fit, independent, references, source

M = 2**56
RESPONSE = dict(response="y", design=independent)
GROUPS = dict(RESPONSE, group="g")
CONTRAST = dict(GROUPS, contrast=["B", "A"])
FIELDS = [col("id", "id"), col("g", "text"), col("y", "int64", unit="1")]


def split(c, power):
    a = (-4, -3, -2, -1, 0, 0, 1, 2, 3, 4)
    b = [2 * i + 3 + 2**power for i in a]
    return rows(c, [("A", x) for x in a] + [("B", x) for x in b])


def split_check(e, method, power):
    shift, f, eta, common, unequal = references["split" + str(power)]
    df = 18 if method == "anova" else 225 / 17
    close(e["statistic"], f)
    close([e["df1"], e["df2"]], [1, df])
    close(e["logP"], common if method == "anova" else unequal, 1e-6)
    if method == "anova":
        close(e["etaSquared"], eta)
    for label, mean, variance in [("A", 0, 20 / 3), ("B", shift, 80 / 3)]:
        arm = e["groups"][label]
        close([arm["mean"], arm["variance"]], [mean, variance])


def study(c):
    failures = []
    total = 0

    def compare(v, method, req, check):
        nonlocal total
        total += 1
        try:
            check(fit(c, v, method, **req))
        except (AssertionError, ValueError, KeyError, TypeError) as err:
            print(total, method, "failed", str(err)[:180], flush=True)
            failures.append((total, method))
        else:
            print(total, method, "matched", flush=True)

    for power in (18, 26, 32, 40):
        v = split(c, power)
        for kind in ("anova", "welch_anova"):

            def check(e, method=kind, delta=power):
                split_check(e, method, delta)

            compare(v, kind, dict(GROUPS, commonVariance=kind == "anova"), check)

    for middle in (True, False):
        # Sum 1, sample count 3. Interleave the small term between
        # opposite signs, then move it to the end.
        b = [M, 1, -M] if middle else [M, -M, 1]
        v = rows(c, [("B", x) for x in b] + [("A", x) for x in [-1, 0, 1]])

        def mean(e):
            close(e["estimate"], Fraction(1, 3))

        compare(
            v,
            "one",
            dict(RESPONSE, where=[dict(column="g", op="eq", value="B")], null="0", nullUnit="1"),
            mean,
        )
        for method in ("welch", "student"):
            compare(v, method, dict(CONTRAST, commonVariance=method == "student"), mean)
        for method in ("anova", "welch_anova"):
            compare(
                v,
                method,
                dict(GROUPS, commonVariance=method == "anova"),
                lambda e: close(e["groups"]["B"]["mean"], Fraction(1, 3)),
            )
        p = source(c, [(i, g, x if g == "B" else 0) for i, x in enumerate(b) for g in "AB"], FIELDS)
        pairs = dict(CONTRAST, design=dict(independent, kind="paired", visit="g"))
        compare(p, "paired", pairs, mean)

    b = [-8 * M, -4 * M, -M, 0, 0, 0, 1, M, 4 * M, 8 * M]
    a = [-5, -4, -3, -2, -1, 1, 2, 3, 4, 5]
    v = rows(c, [("A", x) for x in a] + [("B", x) for x in b])
    # Symmetric trimming keeps six positions with sum 1 and sum 0.
    compare(v, "yuen", CONTRAST, lambda e: close(e["estimate"], Fraction(1, 6)))

    # sum(y)=0. The sample covariance is (M+1-M+1)/(4-1).
    obs = [(M, 1), (1, 1), (M, -1), (-1, -1)]
    for order in (obs, [obs[i] for i in (0, 2, 1, 3)]):
        v = source(c, order, [col(name, "int64", unit="1") for name in ("x", "y")])
        compare(
            v,
            "covariance",
            dict(columns=["x", "y"]),
            lambda e: close(e["pairs"][0]["estimate"], Fraction(2, 3)),
        )
    assert not failures, failures
    print(total, "separated and cancelling contrasts checked against analytic or R targets")


if __name__ == "__main__":
    with lab() as c:
        study(c)
