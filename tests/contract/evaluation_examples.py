"""Independent probabilities and positions for the complete evaluation comparison."""

# SPDX-License-Identifier: Apache-2.0
import math

from domain import close, col
from summary_examples import pair

long_title = "Last binomial input"
many_title = "Changed count cutoffs"
tail_title = "Positive chi-square tails"
gap_title = "Selection gaps"
version = "distribution@1.0.5"


def calculation(family, action, **params):
    return dict(
        method=version,
        distribution=family,
        operation=action,
        parameters=params,
        response="x",
        floatReview=True,
    )


def values(c, title, spec, left, right, field=None):
    columns = [field or col("x", "int64", unit="1")]
    versions = pair(c, title, columns, [(n,) for n in left], [(n,) for n in right])
    return versions, [c.fit(v, spec) for v in versions]


def page(c, r, offset):
    return c.get("/runs/" + r["id"] + "/diagnostics?offset=" + str(offset) + "&limit=1")["items"][0]


def last(c):
    # Four fair coin flips. Of the 16 outcomes only HHHH exceeds
    # three heads. No outcome exceeds four. One edit after 9,999 rows.
    spec = calculation("binom", "survival", n=4, probability=0.5)
    first = [3] * 10000
    versions, runs = values(c, long_title, spec, first, [*first[:-1], 4])
    a, b = runs
    for r in runs:
        assert r["result"]["counts"] == dict(total=10000, selected=10000, used=10000)
        assert len(r["result"]["diagnostics"]) == 40
        close(r["result"]["estimates"]["values"], [1 / 16] * 40)
    assert a["result"]["diagnostics"] == b["result"]["diagnostics"]
    before, after = [page(c, r, 9999) for r in runs]
    assert before["record"] == after["record"] == 10000 and before["input"] == 3 and after["input"] == 4
    close(before["value"], 1 / 16)
    assert after == dict(record=10000, input=4, value=0, boundary=True)
    return versions, runs


def counts(c):
    # For two flips the lower tail reaches 1/4 at 0 and 3/4 at 1.
    # A difference of one millionth crosses the first jump, but both
    # 1/2 and 3/4 have cutoff one. These integer answers must be exact.
    spec = calculation("binom", "quantile", n=2, probability=0.5)
    probs = ["0.25"] * 400 + ["0.5"]
    shifted = ["0.250001"] * 400 + ["0.75"]
    versions, runs = values(c, many_title, spec, probs, shifted, col("x", "decimal", unit="1", scale=6))
    for i, run in enumerate(runs):
        assert run["result"]["estimates"]["values"] == [i] * 40
        assert page(c, run, 399)["value"] == i and page(c, run, 400)["value"] == 1
    return versions, runs


def tails(c):
    # At two df the chi-square upper probability is exp(-x/2).
    # Both values are strictly positive but below the binary64 range.
    spec = calculation("chisq", "survival", df=2)
    versions, runs = values(c, tail_title, spec, [1600], [1602])
    for run, log in zip(runs, [-800, -801], strict=True):
        row = page(c, run, 0)
        assert row["value"] is None and "boundary" not in row
        assert abs(row["logValue"] - log) <= 1e-6
    return versions, runs


def gaps(c):
    # Position 2 leaves and 4 enters. Shared positions 1,3,5 survive.
    # For F(2,2), P(X>x)=1/(1+x). At 3 the probability falls
    # from 1/2 to 1/4. The two result files place it at 3 and 2.
    fields = [col("x", "int64", unit="1"), col("arm", "text")]
    left = [(1, g) for g in "BABCB"]
    right = [*left[:2], (3, "B"), *left[3:]]
    versions = pair(c, gap_title, fields, left, right)
    spec = calculation("f", "survival", df1=2, df2=2)
    runs = []
    for v, label, positions in zip(versions, "CA", ([1, 2, 3, 5], [1, 3, 4, 5]), strict=True):
        req = dict(spec, exploratory=True, where=[dict(column="arm", op="ne", value=label)])
        r = c.fit(v, req)
        rows = r["result"]["diagnostics"]
        assert [row["record"] for row in rows] == positions
        close(
            [row["value"] for row in rows],
            [0.5, 0.5, 0.5, 0.5] if label == "C" else [0.5, 0.25, 0.5, 0.5],
        )
        runs.append(r)
    return versions, runs


def densities(c):
    # The density at the mean can exceed one. Poisson(1) gives the
    # same mass at zero and one. Student(1) has the Cauchy CDF.
    cases = [
        (
            calculation("norm", "density", location=0, scale=0.25),
            [4, 4 * math.exp(-8)],
            math.sqrt(2 * math.pi),
            "m",
        ),
        (calculation("pois", "density", mean=1), [1, 1], math.e, "1"),
        (calculation("t", "cdf", df=1), [1 / 2, 3 / 4], 1, "1"),
    ]
    for spec, numerators, denominator, unit in cases:
        _, runs = values(
            c, "Single input " + spec["distribution"], spec, [0], [1], col("x", "int64", unit=unit)
        )
        close([page(c, r, 0)["value"] for r in runs], [k / denominator for k in numerators])
        yield runs
