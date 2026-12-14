# SPDX-License-Identifier: Apache-2.0
"""Preserve tiny tails and distinguish a mathematical zero from binary64 underflow."""

import math

from client import lab
from domain import col, references, source
from secondary import secondary


def run(c):
    errors = []
    for label, family, x, params in [
        ("tailNormal", "norm", 40, dict(location=0, scale=1)),
        ("tailChi", "chisq", 2000, dict(df=12)),
        ("tailPoisson", "pois", 200, dict(mean=1)),
        ("tailBinomial", "binom", 899, dict(n=1000, probability="0.01")),
        ("tailF", "f", 10000, dict(df1=12, df2=400)),
        ("extremeT", "t", 100, dict(df=100)),
    ]:
        v = source(c, [(x,)], [col("x", "int64", unit="1")])
        r = c.fit(
            v,
            dict(
                method="distribution@1.0.5",
                distribution=family,
                operation="survival",
                parameters=params,
                response="x",
                floatReview=True,
            ),
        )
        d = r["result"]["diagnostics"][0]
        actual = d.get("logValue")
        if actual is None and (d["value"] or 0) > 0:
            actual = math.log(d["value"])
        ref = secondary[label][0] - (math.log(2) if family == "t" else 0)
        if actual is None or not math.isfinite(actual) or abs(actual - ref) > 1e-6 or d["value"] == 0:
            errors.append((label, d, ref))
    assert not errors, errors
    print("Log survival functions for all six distribution families passed", flush=True)


def lower_and_boundary(c):
    def compute(x, family, op, params):
        v = source(c, [(x,)], [col("x", "decimal", unit="1", scale=5)])
        req = dict(
            method="distribution@1.0.5",
            distribution=family,
            operation=op,
            parameters=params,
            response="x",
            floatReview=True,
        )
        return v, req, c.fit(v, req)["result"]["diagnostics"][0]

    for label, family, x, params in [
        ("lowerChi", "chisq", 0.125, dict(df=400)),
        ("lowerT", "t", -100000, dict(df=100)),
        ("lowerF", "f", "0.00001", dict(df1=400, df2=12)),
        ("lowerPoisson", "pois", 5, dict(mean=1000)),
        ("lowerBinomial", "binom", 10, dict(n=1000, probability=0.9)),
        ("densityPoisson", "pois", 200, dict(mean=1)),
        ("densityBinomial", "binom", 900, dict(n=1000, probability=0.01)),
        ("pBeyond", "norm", 38.5, dict(location=0, scale=1)),
    ]:
        op = "density" if label.startswith("density") else "survival" if label == "pBeyond" else "cdf"
        v, req, row = compute(x, family, op, params)
        assert row["value"] is None and abs(row["logValue"] - references[label][0]) <= 1e-6, (label, row)
    old = c.post(
        "/versions/" + v["id"] + "/preview", dict(req, method="distribution@1.0.0"), expected=422
    )
    assert old["error"]["code"] == "METHOD"
    for x, family, op, params in [
        (10, "binom", "survival", dict(n=10, probability=0.2)),
        (9, "binom", "cdf", dict(n=10, probability=1)),
        (1, "binom", "density", dict(n=10, probability=0)),
        (0, "chisq", "cdf", dict(df=2)),
        (0, "f", "density", dict(df1=3, df2=4)),
    ]:
        _, _, row = compute(x, family, op, params)
        assert row["value"] == 0 and row["boundary"] and "logValue" not in row
    print("Tiny lower tails, discrete mass, five genuine zeros and old-version refusal passed")


if __name__ == "__main__":
    with lab() as c:
        run(c)
        lower_and_boundary(c)
