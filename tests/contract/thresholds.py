# SPDX-License-Identifier: Apache-2.0
"""Two-sided checks for numerical identifiability and robust variance safeguards."""

import json
from decimal import Decimal
from fractions import Fraction
from itertools import product

from client import lab
from domain import col, here, independent, source


def threshold(c):
    frozen = json.loads((here / "conditioning.json").read_text())
    args = dict(
        design=independent, response="y", predictors=["x", "w"], floatReview=True, method="linear@1.0.2"
    )
    for bound in frozen["conditions"]:
        d = bound["digits"]
        delta = Decimal(1).scaleb(-d)
        values = [
            (i, x, Decimal(x) + delta * z, 10 + 2 * x + noise)
            for i, (x, z, noise) in enumerate(product((-1, 1), repeat=3))
        ]
        cols = [
            col("id", "id"),
            col("x", "int64", unit="1"),
            col("w", "decimal", unit="1", scale=d),
            col("y", "int64", unit="m"),
        ]
        v = source(c, values, cols)
        expect = bound["class"]
        if expect in ("RANK_LOSS", "ILL_CONDITIONED"):
            state = c.fit(v, args, error=expect)
            assert not state.get("run")
        else:
            result = c.fit(v, args)["result"]
            assert ("SCALED_CONDITION" in result["warnings"]) == (expect == "SCALED_CONDITION")
            e = result["estimates"]
            assert e["rank"] == 3 and e["residualDf"] == 5 and e["relativeCutoff"] == 8 * 2.0**-52
            assert (e["scaledCondition"] > 1e8) == (Decimal(bound["condition"]) > 10**8)
        print("scaled design", d, expect, flush=True)
    for bound in frozen["leverage"]:
        values = [
            (i, x, y)
            for i, (x, y) in enumerate(
                zip([*range(6), bound["limit"]], [1, 7, 4, 3, 8, 2, 14], strict=True)
            )
        ]
        cols = [col("id", "id"), col("x", "int64", unit="1"), col("y", "int64", unit="m")]
        v = source(c, values, cols)
        ols = c.fit(v, dict(args, predictors=["x"]))["result"]
        gap = 1 - ols["diagnostics"][-1]["leverage"]
        assert abs(gap - float(Fraction(bound["gap"]))) <= 1e-12
        assert (gap <= 1e-12) == (bound["class"] == "LEVERAGE")
        robust = dict(args, predictors=["x"], method="hc3@1.0.2")
        if gap <= 1e-12:
            c.fit(v, robust, error="LEVERAGE")
        else:
            terms = c.fit(v, robust)["result"]["estimates"]["coefficients"]
            assert all(t["se"] > 0 for t in terms)
        print("leverage", bound["class"], flush=True)


if __name__ == "__main__":
    with lab() as client:
        threshold(client)
