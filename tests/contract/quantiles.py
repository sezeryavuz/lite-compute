"""Compare all six quantile families with R and independently invert discrete CDFs."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys

from client import lab
from domain import col, here, method_id, references

sys.path.insert(0, str(here))
from quantile_reference import discrete

GRID = [
    ("norm", "Normal", dict(location=-3, scale=2)),
    ("t", "Student", dict(df=2)),
    ("chisq", "Chi", dict(df=2)),
    ("f", "Ratio", dict(df1=2, df2=2)),
    ("binom", "Binomial", dict(n=19, probability=0.25)),
    ("pois", "Poisson", dict(mean=2.5)),
]


def probabilities(c, targets):
    raw = "target\n" + "".join(repr(p) + "\n" for p in targets)
    spec = dict(format="csv", floatReview=True, columns=[col("target", "float64", unit="1")])
    return c.upload(c.dataset("Reviewed binary probabilities"), raw.encode(), spec)


def compute(c, v, family, params):
    req = dict(
        method=method_id("distribution"),
        floatReview=True,
        response="target",
        distribution=family,
        operation="quantile",
        parameters=params,
    )
    if family == "norm":
        req["quantileUnit"] = "m"
    r = c.fit(v, req)
    estimates = r["result"]["estimates"]
    assert estimates["unit"] == ("m" if family == "norm" else "1")
    entries = []
    while len(entries) < estimates["n"]:
        page = c.get("/runs/" + r["id"] + "/diagnostics?limit=200&offset=" + str(len(entries)))["items"]
        assert page
        entries.extend(page)
    assert len(entries) == estimates["n"]
    assert [row["value"] for row in entries[:40]] == estimates["values"]
    return entries


def run(c):
    failures = []
    observations = 0

    def compare(family, params, targets, entries, expected):
        nonlocal observations
        differences = []
        for p, row, q in zip(targets, entries, expected, strict=True):
            assert row["input"] == p
            got = row["value"]
            observations += 1
            if family in ("binom", "pois"):
                accept = got == q
            else:
                accept = math.isfinite(got) and abs(got - q) <= 1e-12 + 1e-10 * abs(q)
            if not accept:
                differences.append((p, got, q))
        print(family, params, len(differences), "mismatches in", len(entries), flush=True)
        if differences:
            failures.append((family, params, len(differences), differences[:3]))

    grid = references["probGrid"]
    v = probabilities(c, grid)
    for family, key, params in GRID:
        compare(family, params, grid, compute(c, v, family, params), references["q" + key])
    for family, params, targets, expected in discrete():
        v = probabilities(c, targets)
        compare(family, params, targets, compute(c, v, family, params), expected)
    v = probabilities(c, grid)
    for name, params, key in [
        ("binom", dict(n=10**9, probability=0.5), "qBinomialLarge"),
        ("pois", dict(mean=10**6), "qPoissonLarge"),
    ]:
        compare(name, params, grid, compute(c, v, name, params), references[key])
    # An odd number of fair tosses has exactly half its mass below
    # the centre. Both central masses exceed 1/(n+1).
    near = [math.nextafter(0.5, 0), 0.5, math.nextafter(0.5, 1)]
    v = probabilities(c, near)
    for chance, answer in [(0, [0] * 3), (1, [999999999] * 3), (0.5, [499999999] * 2 + [500000000])]:
        params = dict(n=999999999, probability=chance)
        compare("binom", params, near, compute(c, v, "binom", params), answer)
    assert observations == 54 + 1673 + 18 + 9
    assert not failures, failures
    print(observations, "quantiles matched independent targets")


if __name__ == "__main__":
    with lab() as c:
        run(c)
