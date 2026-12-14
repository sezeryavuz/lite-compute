"""Verify every ordered count at the vector limit and refuse one extra input."""

# SPDX-License-Identifier: Apache-2.0
import math

from client import lab
from domain import method_id
from quantiles import compute, probabilities


def run(c):
    # A shuffled grid spans less than one mass either side of the split.
    # With an odd number of fair tosses, the two central atoms are tied
    # for largest, so each mass is at least 1/(n+1).
    values = [0.5 + ((i * 7919) % 10000 - 5000) * 2**-53 for i in range(10000)]
    assert len(set(values)) == 10000
    params = dict(n=999999999, probability=0.5)
    rows = compute(c, probabilities(c, values), "binom", params)
    for p, row in zip(values, rows, strict=True):
        assert p == row["input"]
        assert row["value"] == (499999999 if p <= 0.5 else 500000000)
    v = probabilities(c, values + [0.75])
    req = dict(
        method=method_id("distribution"),
        distribution="binom",
        parameters=params,
        operation="quantile",
        response="target",
        floatReview=True,
    )
    path = "/versions/" + v["id"] + "/preview"
    assert c.post(path, req, expected=422)["error"]["code"] == "EVALUATION_LIMIT"
    # At this scale the mode already exceeds the representable count
    # boundary. A density approximation is not a substitute for a cutoff.
    v = probabilities(c, [0.5])
    bad = dict(req, distribution="pois", parameters=dict(mean="1e20"))
    c.fit(v, bad, "NUMERICAL_FAILURE")
    # Smallest strictly positive and largest strictly interior binary64.
    extreme = [math.nextafter(0, 1), math.nextafter(1, 0)] * 2
    rows = compute(c, probabilities(c, extreme), "binom", dict(n=20, probability=0.5))
    assert [r["value"] for r in rows] == [0, 20] * 2
    print("10,000 ordered cutoffs, 10,001 refusal, unresolved count and interior endpoints passed")


if __name__ == "__main__":
    with lab() as c:
        run(c)
